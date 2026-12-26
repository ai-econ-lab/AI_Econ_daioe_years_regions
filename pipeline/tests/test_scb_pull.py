"""Tests for scb.api, scb.regional and scb.national_age with a stand-in SCB."""

from json import JSONDecodeError
from typing import Any

import polars as pl
import pytest
from scb_stand_in import NATIONAL, REGIONAL, SEX, TABLES, FakeSCB

from scb import api
from scb.api import fetch_table, find_key, pull_tables, warn_on_unfetched_tables
from scb.config import TableSpec
from scb.national_age import fetch_national_age
from scb.regional import fetch_regional


@pytest.fixture
def fake_scb(monkeypatch: pytest.MonkeyPatch) -> type[FakeSCB]:
    """Replace the SCB API with the stand-in."""
    monkeypatch.setattr(api, "SCB", FakeSCB)
    monkeypatch.setattr(FakeSCB, "created", [])
    return FakeSCB


@pytest.fixture(autouse=True)
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the waits between tries instead of sleeping."""
    recorded: list[float] = []
    monkeypatch.setattr(api.time, "sleep", recorded.append)
    return recorded


def test_find_key_ignores_case_and_reports_missing_variables() -> None:
    """Variables are found by part of their name; a missing one is an error."""
    variables: dict[str, dict[str, str]] = {"Occupation (SSYK 2012)": {}, "age": {}}

    assert find_key(variables, "occupation") == "Occupation (SSYK 2012)"
    with pytest.raises(KeyError, match="year"):
        find_key(variables, "year")


def test_regional_table_labels_codes_and_drops_totals(
    fake_scb: type[FakeSCB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Numbers stay with their labels; only counties and real occupations stay."""
    values = {
        ("03", "2511", "2", "2021"): "7",
        ("01", "2512", "1", "2020"): "5",
        ("01", "0002", "1", "2020"): "99",
        ("01", "0000", "1", "2020"): "99",
    }
    monkeypatch.setattr(fake_scb, "values", values)

    out = fetch_regional(REGIONAL)

    assert out.schema == {
        "code": pl.String,
        "occupation": pl.String,
        "county_code": pl.String,
        "county": pl.String,
        "sex": pl.String,
        "year": pl.Int64,
        "value": pl.Int64,
    }
    assert out.height == 2 * 2 * 2 * 2
    assert out.filter(pl.col("value") > 0).rows() == [
        ("2511", "Analysts", "03", "Uppsala county", "women", 2021, 7),
        ("2512", "Developers", "01", "Stockholm county", "men", 2020, 5),
    ]
    assert out.equals(out.sort("code", "county_code", "sex", "year"))


def test_regional_query_asks_for_counties_only(fake_scb: type[FakeSCB]) -> None:
    """The country total and the unknown county are not requested."""
    fetch_regional(REGIONAL)

    assert fake_scb.created[0].query["region"] == ["03", "01"]


def test_national_table_uses_age_codes_and_education_totals(
    fake_scb: type[FakeSCB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without education in the query, SCB returns totals over it."""
    values = {("2511", "065-69", "2", "2020"): "7"}
    monkeypatch.setattr(fake_scb, "values", values)

    out = fetch_national_age(NATIONAL)

    assert out.columns == ["code", "occupation", "age", "sex", "year", "value"]
    assert out.filter(pl.col("value") > 0).rows() == [
        ("2511", "Analysts", "065-69", "women", 2020, 7),
    ]
    assert out.height == 2 * 2 * 2
    assert out.equals(out.sort("code", "age", "sex", "year"))
    assert "level of education SUN 2020" not in fake_scb.created[0].query


def test_unpublished_number_is_null(
    fake_scb: type[FakeSCB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SCB's ".." is a missing number, not an error."""
    values = {("2511", "16-24", "1", "2020"): ".."}
    monkeypatch.setattr(fake_scb, "values", values)

    out = fetch_national_age(NATIONAL)

    assert out.filter(pl.col("value").is_null()).select(
        "code", "age", "sex"
    ).rows() == [
        ("2511", "16-24", "men"),
    ]


def test_fetch_table_stops_without_matching_labels(fake_scb: type[FakeSCB]) -> None:
    """A renamed region label is an error, not an empty table."""
    with pytest.raises(RuntimeError, match="municipality"):
        fetch_table(REGIONAL, "region", label_suffix="municipality")


def test_fetch_table_stops_on_a_sex_total(
    fake_scb: type[FakeSCB],
    monkeypatch: pytest.MonkeyPatch,
    waits: list[float],
) -> None:
    """A total next to men and women would count everyone twice; no retry helps."""
    sexes = {**SEX, "1+2": "total"}
    monkeypatch.setitem(TABLES, "NATIONAL", {**TABLES["NATIONAL"], "sex": sexes})
    with pytest.raises(RuntimeError, match="total"):
        fetch_national_age(NATIONAL)
    assert waits == []


@pytest.mark.parametrize("method", ["info", "set_query", "get_data"])
@pytest.mark.parametrize(
    "failure",
    [
        ConnectionError("SCB is unavailable"),
        JSONDecodeError("Expecting value", "Too Many Requests", 0),
        {},
    ],
    ids=["connection", "not JSON", "empty"],
)
def test_passing_failures_are_tried_again(
    failure: Exception | dict[str, Any],
    method: str,
    fake_scb: type[FakeSCB],
    monkeypatch: pytest.MonkeyPatch,
    waits: list[float],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Each call to SCB may fail twice without changing the table."""
    expected = fetch_table(NATIONAL, "age")
    answer = getattr(fake_scb, method)
    failures = [failure, failure]

    def flaky(self: FakeSCB, **query: list[str]) -> Any:
        """Fail like SCB until no failures are left."""
        if not failures:
            return answer(self, **query)
        reply = failures.pop()
        if isinstance(reply, Exception):
            raise reply
        if method == "set_query":  # the real one reads the variables itself
            raise KeyError("variables")
        return reply

    monkeypatch.setattr(fake_scb, method, flaky)

    assert fetch_table(NATIONAL, "age").equals(expected)
    assert len(waits) == 2
    assert min(waits) > 10  # longer than SCB's window for counting calls
    assert capsys.readouterr().out.count("NATIONAL: SCB call failed") == 2


def test_fetch_table_stops_after_the_last_try(
    fake_scb: type[FakeSCB],
    monkeypatch: pytest.MonkeyPatch,
    waits: list[float],
) -> None:
    """A lasting failure names the table and keeps the original error."""
    failure = ConnectionError("SCB is unavailable")

    def fail(self: FakeSCB) -> None:
        """Fail on every call."""
        raise failure

    monkeypatch.setattr(fake_scb, "get_data", fail)

    with pytest.raises(RuntimeError, match="NATIONAL: .* 4 tries") as caught:
        fetch_table(NATIONAL, "age")
    assert caught.value.__cause__ is failure
    assert len(waits) == 3


def test_fetch_table_stops_on_an_empty_reply(
    fake_scb: type[FakeSCB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reply that stays without rows is an error."""
    monkeypatch.setattr(fake_scb, "get_data", lambda self: {"columns": [], "data": []})

    with pytest.raises(RuntimeError, match="NATIONAL: SCB returned no data"):
        fetch_table(NATIONAL, "age")


def test_pull_tables_stops_when_one_table_fails() -> None:
    """A failed download raises instead of leaving years out."""

    def fetch(spec: TableSpec) -> pl.DataFrame:
        """Fail for the table called BROKEN."""
        if spec[-1] == "BROKEN":
            msg = "SCB is unavailable"
            raise ConnectionError(msg)
        return pl.DataFrame({"table": [spec[-1]]})

    frames = pull_tables({"b": REGIONAL, "a": NATIONAL}, fetch)

    assert [(name, frame.item()) for name, frame in frames.items()] == [
        ("b", "REGIONAL"),
        ("a", "NATIONAL"),
    ]
    with pytest.raises(ConnectionError):
        pull_tables({"good": REGIONAL, "bad": (*REGIONAL[:4], "BROKEN")}, fetch)


def test_folder_listing_is_tried_again(
    fake_scb: type[FakeSCB],
    monkeypatch: pytest.MonkeyPatch,
    waits: list[float],
) -> None:
    """The check for new tables also survives an empty reply."""
    known = {"id": "REGIONAL", "type": "t", "text": "Known", "updated": "2024"}
    replies = iter([[], [known]])
    monkeypatch.setitem(TABLES, REGIONAL[-2], {})
    monkeypatch.setattr(fake_scb, "info", lambda self: next(replies))

    warn_on_unfetched_tables({"known": REGIONAL})

    assert len(waits) == 1


@pytest.mark.parametrize("on_github", [True, False])
def test_warning_names_only_tables_that_are_not_fetched(
    on_github: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A new table is logged, and annotated under GitHub Actions."""

    class FakeFolder:
        """Mimic an SCB folder with a known table, a new table and a subfolder."""

        def __init__(self, *path: str) -> None:
            """Accept only the folder, without a table ID."""
            assert path == REGIONAL[:-1]

        def info(self) -> list[dict[str, str]]:
            """Return the folder contents."""
            return [
                {"id": "REGIONAL", "type": "t", "text": "Known", "updated": "2024"},
                {"id": "NEW", "type": "t", "text": "2025 on", "updated": "2026"},
                {"id": "FOLDER", "type": "l", "text": "Older"},
            ]

    monkeypatch.setattr(api, "SCB", FakeFolder)
    if on_github:
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
    else:
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    warn_on_unfetched_tables({"known": REGIONAL})

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == (2 if on_github else 1)
    assert "WARNING: SCB table NEW (2025 on, updated 2026) is not fetched" in lines[0]
    if on_github:
        assert lines[1].startswith("::warning title=New SCB table::SCB table NEW ")

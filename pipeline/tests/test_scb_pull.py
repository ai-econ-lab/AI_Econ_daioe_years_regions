"""Tests for scb.api, scb.regional and scb.national_age with a stand-in SCB."""

from itertools import product
from typing import Any

import polars as pl
import pytest

from scb import api
from scb.api import fetch_table, find_key, pull_tables, warn_on_unfetched_tables
from scb.config import TableSpec
from scb.national_age import fetch_national_age
from scb.regional import fetch_regional

REGIONAL: TableSpec = ("en", "AM", "AM0208", "AM0208M", "REGIONAL")
NATIONAL: TableSpec = ("en", "AM", "AM0208", "AM0208E", "NATIONAL")

OCCUPATION: dict[str, str] = {
    "2512": "Developers",
    "2511": "Analysts",
    "0002": "occupations unidentifiable",
    "0000": "all occupations",
}
SEX: dict[str, str] = {"1": "men", "2": "women"}
OBSERVATIONS: dict[str, str] = {"N1": "Number"}

# Variables of each stand-in table, in the order SCB uses for its row keys.
TABLES: dict[str, dict[str, dict[str, str]]] = {
    "REGIONAL": {
        "region": {
            "00": "Sweden",
            "03": "Uppsala county",
            "01": "Stockholm county",
            "99": "County unknown",
        },
        "occupation (SSYK 2012)": OCCUPATION,
        "sex": SEX,
        "observations": OBSERVATIONS,
        "year": {"2020": "2020", "2021": "2021"},
    },
    "NATIONAL": {
        "occupation (SSYK 2012)": OCCUPATION,
        "level of education SUN 2020": {"1": "primary", "2": "secondary"},
        "age": {"16-24": "16–24 years", "065-69": "65–69 years"},
        "sex": SEX,
        "observations": OBSERVATIONS,
        "year": {"2020": "2020"},
    },
}


class FakeSCB:
    """Mimic pyscbwrapper's SCB class: answer the query that was set."""

    values: dict[tuple[str, ...], str] = {}
    created: list[FakeSCB] = []

    def __init__(self, *spec: str) -> None:
        """Accept a table specification, like the real class."""
        self.variables = TABLES[spec[-1]]
        self.query: dict[str, list[str]] = {}
        self.created.append(self)

    def info(self) -> dict[str, Any]:
        """Return the codes and labels of each variable."""
        return {
            "variables": [
                {"text": name, "values": [*labels], "valueTexts": [*labels.values()]}
                for name, labels in self.variables.items()
            ],
        }

    def set_query(self, **query: list[str]) -> None:
        """Translate the labels in the query to codes, like the real class."""
        self.query = {
            name: [code for code, label in labels.items() if label in query[short]]
            for name, labels in self.variables.items()
            if (short := name.replace(" ", "")) in query
        }

    def get_data(self) -> dict[str, Any]:
        """Return one row per selected combination, zero unless set in values."""
        names = [name for name in self.query if name != "observations"]
        keys = product(*(self.query[name] for name in names))
        return {
            "columns": [{"text": name} for name in [*names, "Number"]],
            "data": [
                {"key": [*key], "values": [self.values.get(key, "0")]} for key in keys
            ],
        }


@pytest.fixture
def fake_scb(monkeypatch: pytest.MonkeyPatch) -> type[FakeSCB]:
    """Replace the SCB API with the stand-in."""
    monkeypatch.setattr(api, "SCB", FakeSCB)
    monkeypatch.setattr(FakeSCB, "created", [])
    return FakeSCB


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
) -> None:
    """A total next to men and women would count everyone twice."""
    sexes = {**SEX, "1+2": "total"}
    monkeypatch.setitem(TABLES, "NATIONAL", {**TABLES["NATIONAL"], "sex": sexes})
    with pytest.raises(RuntimeError, match="total"):
        fetch_national_age(NATIONAL)


def test_fetch_table_stops_on_an_empty_reply(
    fake_scb: type[FakeSCB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reply without rows is an error."""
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

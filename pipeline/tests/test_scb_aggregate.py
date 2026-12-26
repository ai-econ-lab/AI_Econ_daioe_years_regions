"""Tests for scb.aggregate."""

import polars as pl
import pytest

from scb.aggregate import add_names, aggregate_levels, load_names
from scb.config import NAMES_PATH, NATIONAL_AGE_DIMS, REGIONAL_DIMS


@pytest.fixture
def merged() -> pl.DataFrame:
    """Employment for three 4-digit occupations in one year."""
    return pl.DataFrame(
        {
            "code": ["2511", "2512", "3111"],
            "county_code": ["01"] * 3,
            "county": ["Stockholm county"] * 3,
            "age": ["25-29"] * 3,
            "sex": ["men"] * 3,
            "year": [2014] * 3,
            "value": [10, 20, 5],
        },
    )


@pytest.mark.parametrize("dims", [REGIONAL_DIMS, NATIONAL_AGE_DIMS])
def test_aggregate_levels_sums_by_code_prefix(
    merged: pl.DataFrame,
    dims: list[str],
) -> None:
    """Every level holds the same total, split by shorter codes."""
    out = aggregate_levels(merged, dims)

    assert out.columns == ["level", "ssyk_code", *dims, "value"]
    values = {
        (level, code): value
        for level, code, value in out.select("level", "ssyk_code", "value").iter_rows()
    }
    assert values == {
        ("SSYK4", "2511"): 10,
        ("SSYK4", "2512"): 20,
        ("SSYK4", "3111"): 5,
        ("SSYK3", "251"): 30,
        ("SSYK3", "311"): 5,
        ("SSYK2", "25"): 30,
        ("SSYK2", "31"): 5,
        ("SSYK1", "2"): 30,
        ("SSYK1", "3"): 5,
    }


@pytest.mark.parametrize("dims", [REGIONAL_DIMS, NATIONAL_AGE_DIMS])
def test_aggregate_levels_keeps_dims_apart(
    merged: pl.DataFrame,
    dims: list[str],
) -> None:
    """Groups are only added up within the same value of every dimension."""
    row = merged.head(1)
    changed = {
        "county_code": pl.lit("03"),
        "county": pl.lit("Uppsala county"),
        "age": pl.lit("30-34"),
        "sex": pl.lit("women"),
        "year": pl.lit(2015, dtype=pl.Int64),
    }
    rows = [row, *(row.with_columns(changed[dim].alias(dim)) for dim in dims)]

    out = aggregate_levels(pl.concat(rows), dims).filter(pl.col("level") == "SSYK1")

    assert out["value"].to_list() == [10] * len(rows)


def test_aggregate_levels_counts_a_missing_value_as_zero(merged: pl.DataFrame) -> None:
    """An unpublished number does not remove or empty the row."""
    missing = merged.with_columns(
        value=pl.when(pl.col("code") != "2511").then("value"),
    )

    out = aggregate_levels(missing, NATIONAL_AGE_DIMS)

    values = dict(out.select("ssyk_code", "value").iter_rows())
    assert (values["2511"], values["251"]) == (0, 20)


def test_add_names_labels_and_sorts_rows(merged: pl.DataFrame) -> None:
    """Each code gets its name, and rows and columns follow the fixed order."""
    names = pl.DataFrame({"code": ["2", "3"], "name": ["Advanced", "Higher"]})
    later = merged.with_columns(year=pl.lit(2015, dtype=pl.Int64))
    levels = aggregate_levels(pl.concat([later, merged]), REGIONAL_DIMS).filter(
        pl.col("level") == "SSYK1",
    )
    backwards = levels.sort("ssyk_code", "year", descending=True)

    out = add_names(backwards, names, REGIONAL_DIMS)

    assert out.columns == ["level", "ssyk_code", "occupation", *REGIONAL_DIMS, "value"]
    assert out.select("ssyk_code", "occupation", "year").rows() == [
        ("2", "Advanced", 2014),
        ("2", "Advanced", 2015),
        ("3", "Higher", 2014),
        ("3", "Higher", 2015),
    ]


def test_add_names_reports_codes_without_a_name(
    merged: pl.DataFrame,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A code missing from the names file is logged and its row is kept."""
    names = pl.DataFrame({"code": ["2"], "name": ["Advanced"]})
    levels = aggregate_levels(merged, NATIONAL_AGE_DIMS).filter(
        pl.col("level") == "SSYK1",
    )

    out = add_names(levels, names, NATIONAL_AGE_DIMS)

    assert out.select("ssyk_code", "occupation").rows() == [
        ("2", "Advanced"),
        ("3", None),
    ]
    assert "No occupation name for SSYK codes: ['3']" in capsys.readouterr().out


def test_names_file_has_one_name_per_code_and_all_parents() -> None:
    """The real names file is complete at every SSYK level."""
    names = load_names(NAMES_PATH)
    codes = set(names["code"])

    assert names.columns == ["code", "name"]
    assert names.height == len(codes)
    assert names["name"].null_count() == 0
    assert names["name"].equals(names["name"].str.strip_chars())
    assert {code[:digits] for code in codes for digits in (1, 2, 3)} <= codes

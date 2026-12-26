"""Tests for scb.merge."""

import polars as pl
import pytest

from scb.config import NATIONAL_AGE_KEYS, REGIONAL_KEYS
from scb.merge import merge_tables


def table(values: dict[int, int | None]) -> pl.DataFrame:
    """Build one occupation's table, for one county and age, from yearly values."""
    return pl.DataFrame(
        {"year": list(values), "value": list(values.values())},
        schema={"year": pl.Int64, "value": pl.Int64},
    ).select(
        pl.lit("2511").alias("code"),
        pl.lit("Analysts").alias("occupation"),
        pl.lit("01").alias("county_code"),
        pl.lit("25-29").alias("age"),
        pl.lit("men").alias("sex"),
        "year",
        "value",
    )


@pytest.mark.parametrize("keys", [REGIONAL_KEYS, NATIONAL_AGE_KEYS])
def test_merge_keeps_the_newest_value_for_overlapping_years(keys: list[str]) -> None:
    """The first table wins where years overlap, even with a missing value."""
    newest = table({2020: 50, 2021: 10, 2022: None})
    older = table({2019: 1, 2020: 20, 2021: 30, 2022: 40})

    out = merge_tables([newest, older], keys)

    assert dict(out.select("year", "value").iter_rows()) == {
        2019: 1,
        2020: 50,
        2021: 10,
        2022: None,
    }
    assert out.columns == newest.columns


def test_merge_keeps_every_year_of_separate_tables() -> None:
    """Tables without overlap are stacked and sorted by year."""
    out = merge_tables([table({2016: 3}), table({2014: 1, 2015: 2})], REGIONAL_KEYS)

    assert out["year"].to_list() == [2014, 2015, 2016]


@pytest.mark.parametrize(
    ("column", "keys"),
    [("county_code", REGIONAL_KEYS), ("age", NATIONAL_AGE_KEYS)],
)
def test_merge_keeps_counties_and_ages_apart(column: str, keys: list[str]) -> None:
    """Rows for another county or age are not duplicates."""
    other = table({2020: 2}).with_columns(pl.lit("other").alias(column))

    out = merge_tables([table({2020: 1}), other], keys)

    assert sorted(out["value"]) == [1, 2]


def test_merge_ignores_a_reworded_occupation_name() -> None:
    """One code with two wordings is one occupation, with the newest value."""
    newest = table({2020: 99}).with_columns(occupation=pl.lit("System analysts"))
    older = table({2020: 100})

    out = merge_tables([newest, older], REGIONAL_KEYS)

    assert out.select("occupation", "value").rows() == [("System analysts", 99)]

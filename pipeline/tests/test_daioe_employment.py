"""Tests for daioe.employment."""

import polars as pl
import pytest

from daioe.employment import build_ssyk4_weights, compute_changes


def yearly_counts(counts: list[int], sex: str = "men") -> pl.LazyFrame:
    """Build one occupation's yearly counts from 2014, latest year first."""
    return (
        pl.LazyFrame({"value": counts})
        .select(
            pl.lit("SSYK4").alias("level"),
            pl.lit("2511").alias("ssyk_code"),
            pl.lit(sex).alias("sex"),
            pl.int_range(2014, 2014 + len(counts)).alias("year"),
            "value",
        )
        .reverse()
    )


def test_changes_compare_with_1_3_and_5_years_earlier() -> None:
    """The latest year is compared with the right earlier years."""
    changes = compute_changes(yearly_counts([100, 110, 120, 150, 160, 200]))

    latest = changes.filter(pl.col("year") == 2019).collect().row(0, named=True)

    assert (latest["chg_1y"], latest["chg_3y"], latest["chg_5y"]) == (40, 80, 100)
    assert latest["pct_chg_1y"] == pytest.approx(25.0)
    assert latest["pct_chg_3y"] == pytest.approx(200 / 3)
    assert latest["pct_chg_5y"] == pytest.approx(100.0)


def test_changes_are_null_without_enough_history() -> None:
    """The first years have nothing to compare with."""
    out = compute_changes(yearly_counts([100, 110])).sort("year").collect()

    assert out["chg_1y"].to_list() == [None, 10]
    assert out["chg_3y"].to_list() == [None, None]
    assert out["pct_chg_3y"].to_list() == [None, None]


def test_changes_keep_groups_separate() -> None:
    """One group's first year is never compared with another group's last."""
    counts = pl.concat([yearly_counts([100, 110]), yearly_counts([500, 400], "women")])

    out = compute_changes(counts).sort("sex", "year").collect()

    assert out["chg_1y"].to_list() == [None, 10, None, -100]


def test_change_from_zero_has_no_percentage() -> None:
    """Growth from zero counts as jobs, but its percentage is null."""
    out = compute_changes(yearly_counts([0, 40, 0])).sort("year").collect()

    assert out["chg_1y"].to_list() == [None, 40, -40]
    assert out["pct_chg_1y"].to_list() == [None, None, -100.0]


def test_weights_sum_ssyk4_only() -> None:
    """Counts are summed over the other dimensions, without the higher levels."""
    scb_lf = pl.LazyFrame(
        {
            "level": ["SSYK4", "SSYK4", "SSYK4", "SSYK3"],
            "ssyk_code": ["2511", "2511", "2511", "251"],
            "sex": ["men", "women", "men", "men"],
            "year": [2014, 2014, 2015, 2014],
            "value": [10, 5, 7, 99],
        },
    )

    out = build_ssyk4_weights(scb_lf).sort("year").collect()

    assert out.columns == ["ssyk_code", "year", "total_count"]
    assert out.rows() == [("2511", 2014, 15), ("2511", 2015, 7)]

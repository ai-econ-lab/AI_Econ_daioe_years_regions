"""Tests for daioe.exposure."""

import polars as pl
import pytest

from daioe.exposure import add_exposure_levels, aggregate_level, build_exposure


def scores(
    codes: list[str], values: list[float | None], year: int = 2014
) -> pl.LazyFrame:
    """Build one year of SSYK4 scores with a single metric."""
    return pl.LazyFrame(
        {"code_4": codes, "daioe_x": values},
        schema_overrides={"daioe_x": pl.Float64},
    ).with_columns(
        pl.lit(year, pl.Int64).alias("year"),
        *[pl.col("code_4").str.slice(0, n).alias(f"code_{n}") for n in (1, 2, 3)],
    )


def weighted(
    codes: list[str],
    values: list[float | None],
    weights: list[int | None],
    year: int = 2014,
) -> pl.LazyFrame:
    """Build one year of SSYK4 scores that already have their weights."""
    return scores(codes, values, year).with_columns(
        pl.Series("total_count", weights, dtype=pl.Int64)
    )


def test_simple_and_weighted_means() -> None:
    """The weighted mean follows employment; the simple mean ignores it."""
    lf = weighted(["2511", "2512"], [1.0, 3.0], [30, 10])

    row = aggregate_level(lf, "code_3", "SSYK3").collect().row(0, named=True)

    assert (row["level"], row["ssyk_code"], row["weight_sum"]) == ("SSYK3", "251", 40)
    assert row["daioe_x_avg"] == pytest.approx(2.0)
    assert row["daioe_x_wavg"] == pytest.approx(1.5)


def test_weighted_mean_ignores_unscored_occupations() -> None:
    """An unscored occupation must not pull its group's weighted mean down."""
    lf = weighted(["2511", "2512"], [2.0, None], [10, 90])

    row = aggregate_level(lf, "code_3", "SSYK3").collect().row(0, named=True)

    assert row["daioe_x_wavg"] == pytest.approx(2.0)
    assert row["weight_sum"] == 100


def test_weighted_mean_is_null_without_employment() -> None:
    """With no or unknown employment there is only a simple mean."""
    lf = weighted(["2511", "3111"], [1.0, 2.0], [0, None])

    out = aggregate_level(lf, "code_4", "SSYK4").sort("ssyk_code").collect()

    assert out["daioe_x_avg"].to_list() == [1.0, 2.0]
    assert out["daioe_x_wavg"].to_list() == [None, None]
    assert out["pctl_daioe_x_wavg"].to_list() == [None, None]


def test_unscored_occupation_gets_no_percentile_or_level() -> None:
    """An unscored occupation is left out of the ranking, not ranked highest."""
    lf = weighted(["0110", "2511", "2512", "2513"], [None, 1.0, 2.0, 3.0], [1] * 4)

    ranked = aggregate_level(lf, "code_4", "SSYK4")
    out = add_exposure_levels(ranked).sort("ssyk_code").collect()

    assert out["pctl_daioe_x_avg"].to_list() == [None, 0.0, 50.0, 100.0]
    assert out["pctl_daioe_x_wavg"].to_list() == [None, 0.0, 50.0, 100.0]
    assert out["daioe_x_Level_Exposure"].to_list() == [None, 1, 3, 5]


def test_percentiles_share_ties_and_restart_each_year() -> None:
    """Each year has its own ranking; equal scores get their average rank."""
    codes = ["2511", "2512", "2513"]
    lf = pl.concat(
        [
            weighted(codes, [1.0, 1.0, 5.0], [1] * 3),
            weighted(codes, [9.0, 8.0, 7.0], [1] * 3, year=2015),
        ]
    )

    out = aggregate_level(lf, "code_4", "SSYK4").sort("year", "ssyk_code").collect()

    assert out["pctl_daioe_x_wavg"].to_list() == [25.0, 25.0, 100.0, 100.0, 50.0, 0.0]


def test_single_scored_occupation_has_percentile_zero() -> None:
    """One ranked occupation gets 0 instead of a division by zero."""
    lf = weighted(["0110", "2511"], [None, 4.0], [1, 1])

    out = aggregate_level(lf, "code_4", "SSYK4").sort("ssyk_code").collect()

    assert out["pctl_daioe_x_wavg"].to_list() == [None, 0.0]


def test_exposure_levels_include_the_upper_bound() -> None:
    """A percentile exactly on a bound belongs to the lower level."""
    percentiles = [0.0, 20.0, 20.1, 40.0, 40.1, 60.0, 60.1, 80.0, 80.1, 100.0, None]
    lf = pl.LazyFrame({"pctl_daioe_x_wavg": percentiles, "pctl_daioe_x_avg": 0.0})

    out = add_exposure_levels(lf).collect()

    levels = [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, None]
    assert out["daioe_x_Level_Exposure"].to_list() == levels
    assert out["daioe_x_Level_Exposure"].dtype == pl.Int8
    assert out.columns[2:] == ["daioe_x_Level_Exposure"]


def test_build_exposure_stacks_the_four_ssyk_levels() -> None:
    """Each level has its own codes and ranking, and the same total employment."""
    weights_lf = pl.LazyFrame(
        {"year": [2014] * 2, "ssyk_code": ["2511", "3111"], "total_count": [10, 30]},
    )
    scores_lf = scores(["2511", "2512", "3111"], [1.0, 2.0, 3.0])

    out = build_exposure(scores_lf, weights_lf).sort("level", "ssyk_code").collect()

    columns = ["level", "ssyk_code", "weight_sum", "pctl_daioe_x_avg"]
    assert out.select(columns).rows() == [
        ("SSYK1", "2", 10, 0.0),
        ("SSYK1", "3", 30, 100.0),
        ("SSYK2", "25", 10, 0.0),
        ("SSYK2", "31", 30, 100.0),
        ("SSYK3", "251", 10, 0.0),
        ("SSYK3", "311", 30, 100.0),
        ("SSYK4", "2511", 10, 0.0),
        ("SSYK4", "2512", 0, 50.0),
        ("SSYK4", "3111", 30, 100.0),
    ]


def test_build_exposure_rejects_a_repeated_occupation() -> None:
    """A repeated DAIOE code would count its employment twice, so it is an error."""
    weights_lf = pl.LazyFrame(
        {"year": [2014], "ssyk_code": ["2511"], "total_count": [10]},
    )

    with pytest.raises(pl.exceptions.ComputeError, match="1:1"):
        build_exposure(scores(["2511", "2511"], [1.0, 1.0]), weights_lf).collect()

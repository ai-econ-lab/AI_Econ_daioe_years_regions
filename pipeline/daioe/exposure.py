"""Aggregate DAIOE scores to SSYK1-4 with percentiles and exposure levels."""

import polars as pl

from daioe.config import QUINTILE_BOUNDS


def aggregate_level(lf: pl.LazyFrame, code_col: str, level: str) -> pl.LazyFrame:
    """
    Aggregate the scores to one SSYK level and rank them within each year.

    Parameters
    ----------
    lf : pl.LazyFrame
        SSYK4 scores (``daioe_*``) with ``year``, ``total_count`` and codes.
    code_col : str
        Code column of the level, for example ``"code_3"``.
    level : str
        Name of the level, for example ``"SSYK3"``.

    Returns
    -------
    pl.LazyFrame
        One row per year and code: ``weight_sum``, the simple (``*_avg``) and
        employment weighted (``*_wavg``) means, and their percentiles from 0 to
        100 (``pctl_*``).

    """
    scores = [c for c in lf.collect_schema().names() if c.startswith("daioe_")]
    weight = pl.col("total_count")

    weighted_means = []
    for score in scores:
        # Only count the weight of occupations that have a score; otherwise an
        # unscored occupation pulls its group's mean down.
        scored_weight = pl.when(pl.col(score).is_not_null()).then(weight).sum()
        weighted_means.append(
            pl.when(scored_weight > 0)
            .then((pl.col(score) * weight).sum() / scored_weight)
            .alias(f"{score}_wavg")
        )

    means = pl.col("^daioe_.*_(avg|wavg)$")
    # count() and rank() both skip nulls, so a missing score gets a null
    # percentile instead of being ranked as the most exposed occupation.
    n_ranked = means.count().over("year")
    rank = means.rank(method="average").over("year")

    return (
        lf.group_by(["year", code_col])
        .agg(
            weight.sum().alias("weight_sum"),
            pl.col(scores).mean().name.suffix("_avg"),
            *weighted_means,
        )
        .rename({code_col: "ssyk_code"})
        .with_columns(
            pl.lit(level).alias("level"),
            (
                pl.when(n_ranked > 1)
                .then((rank - 1) / (n_ranked - 1))
                # The only ranked occupation in a year gets percentile 0.
                .otherwise(pl.when(rank.is_not_null()).then(0.0))
                * 100
            ).name.prefix("pctl_"),
        )
    )


def add_exposure_levels(lf: pl.LazyFrame) -> pl.LazyFrame:
    """
    Turn the weighted percentiles into exposure levels 1 (low) to 5 (high).

    Parameters
    ----------
    lf : pl.LazyFrame
        Frame with ``pctl_daioe_*_wavg`` columns.

    Returns
    -------
    pl.LazyFrame
        Input frame with a ``daioe_*_Level_Exposure`` column per percentile. A
        percentile on a bound gets the lower level; a null one gets null.

    """
    first, second, third, fourth = QUINTILE_BOUNDS
    levels = []
    for column in lf.collect_schema().names():
        if not (column.startswith("pctl_daioe_") and column.endswith("_wavg")):
            continue
        percentile = pl.col(column)
        metric = column.removeprefix("pctl_").removesuffix("_wavg")
        levels.append(
            pl.when(percentile.is_null())
            .then(None)
            .when(percentile <= first)
            .then(1)
            .when(percentile <= second)
            .then(2)
            .when(percentile <= third)
            .then(3)
            .when(percentile <= fourth)
            .then(4)
            .otherwise(5)
            .cast(pl.Int8)
            .alias(f"{metric}_Level_Exposure")
        )
    return lf.with_columns(levels)


def build_exposure(daioe_lf: pl.LazyFrame, weights_lf: pl.LazyFrame) -> pl.LazyFrame:
    """
    Build the exposure table for all four SSYK levels.

    Parameters
    ----------
    daioe_lf : pl.LazyFrame
        SSYK4 scores with ``year`` and ``code_1`` to ``code_4``.
    weights_lf : pl.LazyFrame
        Employment (``total_count``) by ``year`` and SSYK4 ``ssyk_code``.

    Returns
    -------
    pl.LazyFrame
        One row per year, level and code.

    Raises
    ------
    polars.exceptions.ComputeError
        On collect, if an occupation appears twice in a year in either frame.

    """
    weighted = daioe_lf.join(
        weights_lf,
        left_on=["year", "code_4"],
        right_on=["year", "ssyk_code"],
        how="left",
        validate="1:1",
    )
    all_levels = pl.concat(
        aggregate_level(weighted, f"code_{digits}", f"SSYK{digits}")
        for digits in (4, 3, 2, 1)
    )
    return add_exposure_levels(all_levels)

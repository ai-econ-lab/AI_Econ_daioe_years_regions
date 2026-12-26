"""Prepare SCB employment: changes over time and SSYK4 weights."""

import polars as pl


def compute_changes(scb_lf: pl.LazyFrame) -> pl.LazyFrame:
    """
    Name the employment count and add its 1, 3 and 5 year changes.

    Every column except ``year`` and ``value`` identifies a group, so this works
    for both the regional and the national age table. Each group's years must be
    consecutive.

    Parameters
    ----------
    scb_lf : pl.LazyFrame
        SCB employment with ``year``, ``value`` and the group columns.

    Returns
    -------
    pl.LazyFrame
        The input columns with ``value`` as ``emp_count``, then ``chg_*y`` and
        ``pct_chg_*y``. Changes are null in years without enough history.

    """
    row_keys = [c for c in scb_lf.collect_schema().names() if c != "value"]
    group_keys = [c for c in row_keys if c != "year"]
    count = pl.col("emp_count")
    prior = {
        lag: count.shift(lag).over(group_keys, order_by="year") for lag in (1, 3, 5)
    }

    return (
        scb_lf.group_by(row_keys)
        .agg(pl.col("value").sum().alias("emp_count"))
        .with_columns(
            *[(count - base).alias(f"chg_{lag}y") for lag, base in prior.items()],
            # Growth from zero has no meaningful percentage.
            *[
                pl.when(base > 0)
                .then((count / base - 1) * 100)
                .alias(f"pct_chg_{lag}y")
                for lag, base in prior.items()
            ],
        )
    )


def build_ssyk4_weights(scb_lf: pl.LazyFrame) -> pl.LazyFrame:
    """
    Sum employment by SSYK4 occupation and year.

    Parameters
    ----------
    scb_lf : pl.LazyFrame
        SCB employment with ``level``, ``ssyk_code``, ``year`` and ``value``.

    Returns
    -------
    pl.LazyFrame
        Frame with ``ssyk_code``, ``year`` and ``total_count``.

    """
    return (
        scb_lf.filter(pl.col("level") == "SSYK4")
        .group_by(["ssyk_code", "year"])
        .agg(pl.col("value").sum().alias("total_count"))
    )

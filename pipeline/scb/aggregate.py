"""Add up SSYK4 employment to all SSYK levels and attach occupation names."""

from pathlib import Path

import polars as pl

from common import log
from scb.config import SSYK_DIGITS


def aggregate_levels(merged: pl.DataFrame, dims: list[str]) -> pl.DataFrame:
    """
    Sum 4-digit employment to SSYK4, SSYK3, SSYK2 and SSYK1.

    Each broader level is a shorter prefix of the 4-digit code. A missing value
    counts as zero.

    Parameters
    ----------
    merged : pl.DataFrame
        Employment by 4-digit ``code`` and ``dims``.
    dims : list[str]
        Columns to keep apart when adding up, such as county, sex and year.

    Returns
    -------
    pl.DataFrame
        All levels stacked, with columns ``level``, ``ssyk_code``, ``dims`` and
        ``value``.

    """
    levels = [
        merged.group_by(
            pl.lit(f"SSYK{digits}").alias("level"),
            pl.col("code").str.slice(0, digits).alias("ssyk_code"),
            *dims,
        ).agg(pl.col("value").sum())
        for digits in SSYK_DIGITS
    ]
    return pl.concat(levels)


def load_names(path: Path) -> pl.DataFrame:
    """Read the occupation name for every SSYK code, at all four levels."""
    return pl.read_csv(path, schema_overrides={"code": pl.String}).with_columns(
        pl.col("name").str.strip_chars(),
    )


def add_names(
    levels: pl.DataFrame,
    names: pl.DataFrame,
    dims: list[str],
) -> pl.DataFrame:
    """
    Attach occupation names and put the rows and columns in a fixed order.

    A code without a name is logged and keeps an empty name.

    Parameters
    ----------
    levels : pl.DataFrame
        Employment at all SSYK levels, from ``aggregate_levels``.
    names : pl.DataFrame
        Columns ``code`` and ``name``, one row per code.
    dims : list[str]
        The same columns as in ``aggregate_levels``.

    Returns
    -------
    pl.DataFrame
        Columns ``level``, ``ssyk_code``, ``occupation``, ``dims`` and
        ``value``. The fixed order makes identical data give identical files.

    """
    named = levels.join(
        names.rename({"name": "occupation"}),
        left_on="ssyk_code",
        right_on="code",
        how="left",
        validate="m:1",
    )
    unnamed = named.filter(pl.col("occupation").is_null())["ssyk_code"].unique()
    if not unnamed.is_empty():
        log(f"WARNING: No occupation name for SSYK codes: {sorted(unnamed)}")
    return named.select("level", "ssyk_code", "occupation", *dims, "value").sort(
        "level",
        "ssyk_code",
        *dims,
    )

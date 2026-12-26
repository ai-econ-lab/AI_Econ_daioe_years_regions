"""Combine tables into one series without overlapping years."""

import polars as pl

from common import log


def merge_tables(tables: list[pl.DataFrame], keys: list[str]) -> pl.DataFrame:
    """
    Stack the tables and keep the newest row where they overlap.

    Parameters
    ----------
    tables : list[pl.DataFrame]
        Cleaned SCB tables, newest first.
    keys : list[str]
        Columns that identify a row. Labels do not belong here, because SCB may
        reword them between tables.

    Returns
    -------
    pl.DataFrame
        One row per combination of ``keys``, sorted by them.

    """
    stacked = pl.concat(
        [
            table.with_columns(pl.lit(rank).alias("source_rank"))
            for rank, table in enumerate(tables)
        ],
    )
    merged = (
        stacked.sort([*keys, "source_rank"])
        .unique(subset=keys, keep="first", maintain_order=True)
        .drop("source_rank")
    )
    log(
        f"Merged {stacked.height:,} rows into {merged.height:,}, "
        f"{merged['year'].min()} to {merged['year'].max()}",
    )
    return merged

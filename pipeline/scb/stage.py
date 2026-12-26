"""
SCB Employment Pipeline.

Downloads yearly employment by occupation from Statistics Sweden (SCB), once by
county and sex and once by age and sex for the whole country. Merges the
overlapping SSYK 2012 tables into one series each, adds them up to all four SSYK
levels, and writes the two parquet files used by pipeline/daioe.
"""

from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from common import SCB_NATIONAL_AGE, SCB_REGIONAL, log
from scb.aggregate import add_names, aggregate_levels, load_names
from scb.config import (
    NAMES_PATH,
    NATIONAL_AGE_DIMS,
    NATIONAL_AGE_KEYS,
    RAW_DIR,
    REGIONAL_DIMS,
    REGIONAL_KEYS,
)
from scb.merge import merge_tables
from scb.national_age import pull_national_age
from scb.regional import pull_regional


def write_output(
    tables: dict[str, pl.DataFrame],
    keys: list[str],
    dims: list[str],
    path: Path,
) -> None:
    """
    Merge downloaded tables, add up all SSYK levels and save the result.

    Parameters
    ----------
    tables : dict[str, pl.DataFrame]
        Cleaned SCB tables by name, newest first.
    keys : list[str]
        Columns that identify a row of the tables.
    dims : list[str]
        Columns kept next to the occupation in the output.
    path : Path
        Where to write the output parquet.

    """
    merged = merge_tables(list(tables.values()), keys)
    final = add_names(aggregate_levels(merged, dims), load_names(NAMES_PATH), dims)
    path.parent.mkdir(parents=True, exist_ok=True)
    final.write_parquet(path)
    log(f"Saved: {path} ({final.height:,} rows)")


def run_scb() -> None:
    """Run the SCB employment pipeline end to end."""
    start = datetime.now(tz=UTC)
    log("=== SCB Employment Pipeline ===")

    # Both downloads come first, so a failure leaves no half-updated outputs.
    regional = pull_regional()
    national_age = pull_national_age()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for name, table in (regional | national_age).items():
        table.write_parquet(RAW_DIR / f"{name}.parquet")

    write_output(regional, REGIONAL_KEYS, REGIONAL_DIMS, SCB_REGIONAL)
    write_output(national_age, NATIONAL_AGE_KEYS, NATIONAL_AGE_DIMS, SCB_NATIONAL_AGE)

    log(f"SCB stage complete in {datetime.now(tz=UTC) - start}")

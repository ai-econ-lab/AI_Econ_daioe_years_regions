"""Download employment by occupation, county and sex."""

import polars as pl

from scb.api import fetch_table, pull_tables, warn_on_unfetched_tables
from scb.config import REGIONAL_KEYS, REGIONAL_TABLES, TableSpec


def fetch_regional(spec: TableSpec) -> pl.DataFrame:
    """Download one regional table, without the national and unknown regions."""
    return (
        fetch_table(spec, "region", label_suffix="county")
        .rename({"dimension_code": "county_code", "dimension_label": "county"})
        .sort(REGIONAL_KEYS)
    )


def pull_regional() -> dict[str, pl.DataFrame]:
    """Download all regional tables, newest first, and check for new ones."""
    warn_on_unfetched_tables(REGIONAL_TABLES)
    return pull_tables(REGIONAL_TABLES, fetch_regional)

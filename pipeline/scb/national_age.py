"""Download employment by occupation, age and sex for the whole country."""

import polars as pl

from scb.api import fetch_table, pull_tables
from scb.config import NATIONAL_AGE_KEYS, NATIONAL_AGE_TABLES, TableSpec


def fetch_national_age(spec: TableSpec) -> pl.DataFrame:
    """Download one national table, with SCB's age codes as the age bands."""
    return (
        fetch_table(spec, "age")
        .rename({"dimension_code": "age"})
        .drop("dimension_label")
        .sort(NATIONAL_AGE_KEYS)
    )


def pull_national_age() -> dict[str, pl.DataFrame]:
    """Download all national age tables, newest first."""
    return pull_tables(NATIONAL_AGE_TABLES, fetch_national_age)

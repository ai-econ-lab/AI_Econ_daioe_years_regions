"""Check that a dataset has the expected columns, groups and years."""

import polars as pl

from checks import EXPECTED_COUNTIES, EXPECTED_LEVELS, EXPECTED_SEXES, KEY
from schema import SCHEMA


def check_schema(df: pl.DataFrame) -> list[str]:
    """Check the columns and dtypes match the typed schema exactly."""
    failures = []

    missing = [name for name in SCHEMA if name not in df.columns]
    if missing:
        failures.append(f"missing columns: {missing}")

    unexpected = [name for name in df.columns if name not in SCHEMA]
    if unexpected:
        failures.append(
            f"unexpected columns (add them to pipeline/schema.py): {unexpected}"
        )

    for name, dtype in SCHEMA.items():
        if name in df.columns and df.schema[name] != dtype:
            failures.append(f"{name}: dtype {df.schema[name]}, expected {dtype}")

    return failures


def check_structure(df: pl.DataFrame) -> list[str]:
    """Check keys, dimensions and year coverage (assumes the schema check passed)."""
    failures = []

    duplicates = df.height - df.select(list(KEY)).unique().height
    if duplicates:
        failures.append(f"{duplicates} duplicate rows on key {list(KEY)}")

    levels = set(df["level"].unique())
    if levels != EXPECTED_LEVELS:
        failures.append(
            f"levels are {sorted(levels)}, expected {sorted(EXPECTED_LEVELS)}"
        )

    counties = df["county_code"].n_unique()
    if counties != EXPECTED_COUNTIES:
        failures.append(f"{counties} counties, expected {EXPECTED_COUNTIES}")

    sexes = df["sex"].n_unique()
    if sexes != EXPECTED_SEXES:
        failures.append(f"{sexes} sex categories, expected {EXPECTED_SEXES}")

    years = sorted(df["year"].unique())
    if years != list(range(years[0], years[-1] + 1)):
        failures.append(f"years are not contiguous: {years}")

    return failures

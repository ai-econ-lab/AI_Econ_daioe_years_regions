"""Shared fixtures: a small dataset that satisfies every check."""

from typing import Any

import polars as pl
import pytest

from schema import COLUMNS, SCHEMA, Column


def schema_default(column: Column) -> Any:
    """A value that satisfies the column's dtype and range."""
    if column.dtype == pl.String:
        return "x"
    if column.dtype == pl.Float64:
        return 5.0
    return max(column.minimum or 0, 3 if column.dtype == pl.Int8 else 100)


@pytest.fixture
def valid_dataset() -> pl.DataFrame:
    """A dataset that satisfies the whole schema (21 counties, 2 years)."""
    codes = {
        "SSYK1": ["0", "1"],
        "SSYK2": ["11"],
        "SSYK3": ["111"],
        "SSYK4": ["1111"],
    }
    base = {column.name: schema_default(column) for column in COLUMNS}
    rows = []
    for level, level_codes in codes.items():
        for code in level_codes:
            # Armed forces (SSYK1 group 0) legitimately has no DAIOE scores.
            unscored = {
                column.name: None
                for column in COLUMNS
                if code == "0" and column.name.startswith(("daioe_", "pctl_"))
            }
            for county in range(1, 22):
                for sex in ("men", "women"):
                    for year in (2023, 2024):
                        rows.append(
                            base
                            | unscored
                            | {
                                "level": level,
                                "ssyk_code": code,
                                "county_code": f"{county:02d}",
                                "sex": sex,
                                "year": year,
                            }
                        )
    return pl.DataFrame(rows, schema=SCHEMA)

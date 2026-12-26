"""Check that the values in a dataset are present and within their ranges."""

from typing import cast

import polars as pl
import polars.selectors as cs

from checks import GUARD_METRIC
from schema import COLUMNS


def column_range(df: pl.DataFrame, column: str) -> tuple[float, float] | None:
    """Minimum and maximum of a numeric column, or None when it is all null."""
    low, high = df[column].min(), df[column].max()
    if low is None or high is None:
        return None
    return cast(float, low), cast(float, high)


def check_values(df: pl.DataFrame) -> list[str]:
    """Check NaN/inf, nulls in non-nullable columns and out-of-range values."""
    failures = []

    for column in df.select(cs.float()).columns:
        bad = df.select(
            (pl.col(column).is_nan() | pl.col(column).is_infinite()).sum(),
        ).item()
        if bad:
            failures.append(f"{column}: {bad} NaN/inf values")

    for column in COLUMNS:
        nulls = df[column.name].null_count()
        if nulls and not column.nullable:
            failures.append(f"{column.name}: {nulls} null values")

        bounds = column_range(df, column.name) if column.dtype.is_numeric() else None
        if bounds is None:
            continue
        low, high = column.minimum, column.maximum
        if (low is not None and bounds[0] < low) or (
            high is not None and bounds[1] > high
        ):
            allowed = f"{'-inf' if low is None else f'{low:g}'}-"
            allowed += "inf" if high is None else f"{high:g}"
            failures.append(
                f"{column.name}: outside {allowed} (min {bounds[0]}, max {bounds[1]})"
            )

    if GUARD_METRIC in df.columns:
        unscored = df.filter(
            (pl.col("level") == "SSYK1") & (pl.col("ssyk_code") != "0"),
        )[GUARD_METRIC].null_count()
        if unscored:
            failures.append(
                f"{GUARD_METRIC}: {unscored} SSYK1 rows (groups 1-9) have no score",
            )

    return failures

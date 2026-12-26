"""Compare a new dataset with the previously published one."""

from typing import cast

import polars as pl


def check_against_previous(df: pl.DataFrame, previous: pl.DataFrame) -> list[str]:
    """Check the new dataset has not shrunk or lost columns or years."""
    failures = []

    lost = sorted(set(previous.columns) - set(df.columns))
    if lost:
        failures.append(f"columns missing versus previous release: {lost}")

    if df.height < previous.height:
        failures.append(f"{df.height} rows, fewer than previous {previous.height}")

    latest, previous_latest = df["year"].max(), previous["year"].max()
    if cast(int, latest) < cast(int, previous_latest):
        failures.append(
            f"latest year {latest} is older than previous {previous_latest}",
        )

    return failures

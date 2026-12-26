"""Gate for the merged DAIOE, SCB and geo dataset.

The pipeline workflow runs it before the new dataset replaces the one in the root
data/. Exits non-zero listing every failed check.

Usage, from pipeline/:
    uv run python validate.py data/daioe_scb_years_all_levels_geo.parquet
    uv run python validate.py NEW.parquet --previous PUBLISHED.parquet
"""

import argparse
import sys
from pathlib import Path

import polars as pl

from checks.previous import check_against_previous
from checks.structure import check_schema, check_structure
from checks.values import check_values


def check_dataset(df: pl.DataFrame) -> list[str]:
    """Run the schema, structure and value checks, stopping at the first failure."""
    for check in (check_schema, check_structure, check_values):
        if failures := check(df):
            return failures
    return []


def main() -> None:
    """Validate a dataset and exit non-zero if any check fails."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("path", type=Path, help="parquet file to validate")
    parser.add_argument("--previous", type=Path, help="previously published parquet")
    args = parser.parse_args()

    df = pl.read_parquet(args.path)
    failures = check_dataset(df)
    if args.previous is not None:
        failures += check_against_previous(df, pl.read_parquet(args.previous))

    if failures:
        print(f"FAILED: {len(failures)} check(s) on {args.path}")
        for failure in failures:
            print(f"  - {failure}")
        sys.exit(1)
    print(f"OK: {args.path} passed all checks ({df.height} rows)")


if __name__ == "__main__":
    main()

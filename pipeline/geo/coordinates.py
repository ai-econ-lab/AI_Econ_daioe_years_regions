"""Load the checked-in reference table of county coordinates."""

from pathlib import Path

import polars as pl

from checks import EXPECTED_COUNTIES

COORDINATES_CSV: Path = Path(__file__).resolve().parent / "county_coordinates.csv"


def load_county_coordinates(path: Path) -> pl.DataFrame:
    """Load and validate the table of county codes, names and coordinates."""
    df = pl.read_csv(
        path,
        schema_overrides={
            "county_code": pl.String,
            "county": pl.String,
            "county_lat": pl.Float64,
            "county_lon": pl.Float64,
        },
    ).select("county_code", "county", "county_lat", "county_lon")

    if df.height != EXPECTED_COUNTIES:
        msg = f"Expected {EXPECTED_COUNTIES} counties, found {df.height}"
        raise ValueError(msg)

    if df["county_lat"].has_nulls() or df["county_lon"].has_nulls():
        msg = f"{path.name} contains null coordinates"
        raise ValueError(msg)

    return df

"""
Geo Pipeline.

Reads the regional dataset written by the DAIOE stage, adds the coordinates of
each county, and writes the dataset the app reads.
"""

import polars as pl

from common import DAIOE_REGIONAL, DATASET, log
from geo.coordinates import COORDINATES_CSV, load_county_coordinates
from geo.merge import merge


def run_geo() -> None:
    """Join the county coordinates onto the DAIOE dataset and write the result."""
    log("=== Geo Pipeline ===")
    coordinates = load_county_coordinates(COORDINATES_CSV)
    merge(pl.scan_parquet(DAIOE_REGIONAL), coordinates.lazy()).sink_parquet(DATASET)
    log(f"Saved: {DATASET}")

"""Join county coordinates onto the DAIOE and SCB dataset."""

import polars as pl

COORDINATE_COLUMNS = ("county_code", "county_lat", "county_lon")

# Fixed row order, so identical data always gives identical files. Without it
# every run looks like a data change to git.
SORT_KEY = ("year", "county_code", "level", "ssyk_code", "sex")


def merge(daioe: pl.LazyFrame, coordinates: pl.LazyFrame) -> pl.LazyFrame:
    """Left join county coordinates onto the dataset in canonical row order."""
    coords = coordinates.select(COORDINATE_COLUMNS)
    return daioe.join(coords, on="county_code", how="left").sort(SORT_KEY)

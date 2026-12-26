"""Tests for the reference table of county coordinates."""

from pathlib import Path

import polars as pl
import pytest

from geo.coordinates import COORDINATES_CSV, load_county_coordinates


def test_checked_in_table_has_21_distinct_counties() -> None:
    """The tracked CSV loads, with codes as text so 01 keeps its zero."""
    coordinates = load_county_coordinates(COORDINATES_CSV)
    assert dict(coordinates.schema) == {
        "county_code": pl.String,
        "county": pl.String,
        "county_lat": pl.Float64,
        "county_lon": pl.Float64,
    }
    assert coordinates["county_code"].n_unique() == 21
    assert coordinates["county_code"][0] == "01"


def test_missing_county_fails(tmp_path: Path) -> None:
    """A table with 20 counties is rejected."""
    path = tmp_path / "coordinates.csv"
    load_county_coordinates(COORDINATES_CSV).head(20).write_csv(path)
    with pytest.raises(ValueError, match="Expected 21 counties, found 20"):
        load_county_coordinates(path)


@pytest.mark.parametrize("column", ["county_lat", "county_lon"])
def test_null_coordinates_fail(tmp_path: Path, column: str) -> None:
    """One empty latitude or longitude is enough to reject the table."""
    path = tmp_path / "coordinates.csv"
    load_county_coordinates(COORDINATES_CSV).with_columns(
        pl.when(pl.col("county_code") != "14").then(column).alias(column)
    ).write_csv(path)
    with pytest.raises(ValueError, match="null coordinates"):
        load_county_coordinates(path)

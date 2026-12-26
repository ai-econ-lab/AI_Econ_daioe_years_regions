"""Tests on the tracked dataset and boundaries that the app reads."""

import json

import polars as pl
import pytest

from common import APP_DATA_DIR, DATASET
from geo.boundaries import BOUNDARIES, ISO_TO_SCB, check_county_codes
from schema import SCHEMA
from validate import check_dataset


@pytest.fixture(scope="module")
def dataset() -> pl.DataFrame:
    """Return the dataset tracked in the root data folder."""
    return pl.read_parquet(APP_DATA_DIR / DATASET.name)


def test_tracked_dataset_passes_the_gate(dataset: pl.DataFrame) -> None:
    """The dataset in the repository passes every check."""
    assert check_dataset(dataset) == []


def test_tracked_dataset_matches_the_schema_exactly(dataset: pl.DataFrame) -> None:
    """Names and dtypes are those of the typed schema."""
    assert dict(dataset.schema) == SCHEMA


def test_boundaries_cover_every_county_in_the_dataset(dataset: pl.DataFrame) -> None:
    """The map has one boundary for each county, and the ISO mapping agrees."""
    dataset_codes = dataset["county_code"].unique().to_list()
    boundary_codes = [
        feature["properties"]["county_code"]
        for feature in json.loads(BOUNDARIES.read_text(encoding="utf-8"))["features"]
    ]
    check_county_codes(boundary_codes, dataset_codes)
    assert sorted(dataset_codes) == sorted(ISO_TO_SCB.values())

"""Tests for the join of county coordinates and for the geo stage."""

from pathlib import Path

import polars as pl
import pytest

from geo import stage
from geo.coordinates import COORDINATES_CSV, load_county_coordinates
from geo.merge import SORT_KEY, merge


def daioe_frame() -> pl.DataFrame:
    """Rows deliberately out of canonical order, one county without coordinates."""
    return pl.DataFrame(
        {
            "year": [2024, 2023, 2024, 2023],
            "county_code": ["03", "01", "01", "99"],
            "level": ["SSYK1"] * 4,
            "ssyk_code": ["1"] * 4,
            "sex": ["men"] * 4,
            "emp_count": [1, 2, 3, 4],
        }
    )


def coordinates_frame() -> pl.DataFrame:
    """Two counties, with a name column that must not reach the dataset."""
    return pl.DataFrame(
        {
            "county_code": ["01", "03"],
            "county_lat": [59.3, 59.9],
            "county_lon": [18.0, 17.6],
            "county_name": ["Stockholm", "Uppsala"],
        }
    )


@pytest.fixture
def stage_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the stage at a small input in a temporary folder; return its output."""
    source, output = tmp_path / "daioe.parquet", tmp_path / "dataset.parquet"
    daioe_frame().write_parquet(source)
    monkeypatch.setattr(stage, "DAIOE_REGIONAL", source)
    monkeypatch.setattr(stage, "DATASET", output)
    return output


def test_merge_adds_coordinates_and_keeps_every_row() -> None:
    """An unknown county keeps its rows, with null coordinates."""
    merged = merge(daioe_frame().lazy(), coordinates_frame().lazy()).collect()
    assert merged.height == 4
    assert {"county_lat", "county_lon"} <= set(merged.columns)
    assert "county_name" not in merged.columns
    unmatched = merged.filter(pl.col("county_code") == "99")
    assert unmatched["county_lat"].to_list() == [None]


def test_merge_orders_rows_canonically() -> None:
    """The output is sorted by the fixed key whatever the input order."""
    merged = merge(daioe_frame().lazy(), coordinates_frame().lazy()).collect()
    keys = merged.select(SORT_KEY).rows()
    assert keys == sorted(keys)


def test_run_geo_writes_the_dataset(stage_output: Path) -> None:
    """The stage joins the checked-in coordinates onto every row."""
    stage.run_geo()
    written = pl.read_parquet(stage_output)
    assert written.height == 4
    stockholm = load_county_coordinates(COORDINATES_CSV).row(
        by_predicate=pl.col("county_code") == "01", named=True
    )
    rows = written.filter(pl.col("county_code") == "01")
    assert rows["county_lat"].to_list() == [stockholm["county_lat"]] * 2
    assert rows["county_lon"].to_list() == [stockholm["county_lon"]] * 2


def test_run_geo_fails_without_coordinates(
    stage_output: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dataset without coordinates is not the published product."""
    monkeypatch.setattr(stage, "COORDINATES_CSV", tmp_path / "missing.csv")
    with pytest.raises(FileNotFoundError):
        stage.run_geo()
    assert not stage_output.exists()

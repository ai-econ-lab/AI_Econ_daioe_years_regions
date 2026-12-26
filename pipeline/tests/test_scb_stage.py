"""Tests for scb.stage, using a stand-in for the SCB downloads."""

from pathlib import Path

import polars as pl
import pytest

from scb import api, national_age, regional, stage
from scb.config import NATIONAL_AGE_TABLES, REGIONAL_TABLES, TableSpec

ALL_TABLES: dict[str, TableSpec] = REGIONAL_TABLES | NATIONAL_AGE_TABLES


class FakeFolder:
    """Mimic SCB's folder listing with one table the pipeline does not fetch."""

    def __init__(self, *path: str) -> None:
        """Accept a folder path, like the real class."""

    def info(self) -> list[dict[str, str]]:
        """Return the folder contents."""
        return [{"id": "NEW", "type": "t", "text": "New years", "updated": "2026"}]


@pytest.fixture
def outputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Send everything the stage writes to a temporary folder."""
    paths = (tmp_path / "out" / "regional.parquet", tmp_path / "out" / "age.parquet")
    monkeypatch.setattr(stage, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(stage, "SCB_REGIONAL", paths[0])
    monkeypatch.setattr(stage, "SCB_NATIONAL_AGE", paths[1])
    monkeypatch.setattr(api, "SCB", FakeFolder)
    return paths


def fake_downloads(
    monkeypatch: pytest.MonkeyPatch,
    broken: TableSpec | None = None,
) -> None:
    """Let every download return one row for 2020, except the broken table."""

    def fetch(spec: TableSpec, dimension: str, label_suffix: str = "") -> pl.DataFrame:
        """Return a value that tells the tables apart, or fail."""
        if spec == broken:
            msg = "SCB is unavailable"
            raise ConnectionError(msg)
        return pl.DataFrame(
            {
                "code": ["2511"],
                "occupation": ["Analysts"],
                "dimension_code": [f"{dimension} code"],
                "dimension_label": [f"{dimension} label"],
                "sex": ["men"],
                "year": [2020],
                "value": [list(ALL_TABLES.values()).index(spec) + 1],
            },
        )

    monkeypatch.setattr(regional, "fetch_table", fetch)
    monkeypatch.setattr(national_age, "fetch_table", fetch)


def test_stage_writes_both_outputs_from_the_newest_tables(
    outputs: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Each output has all SSYK levels and the newest table's value."""
    fake_downloads(monkeypatch)

    stage.run_scb()

    by_county, by_age = (pl.read_parquet(path) for path in outputs)
    levels = ["SSYK1", "SSYK2", "SSYK3", "SSYK4"]
    assert by_county.drop("occupation").rows() == [
        (level, "2511"[: rank + 1], "region code", "region label", "men", 2020, 1)
        for rank, level in enumerate(levels)
    ]
    assert by_age.drop("occupation").rows() == [
        (level, "2511"[: rank + 1], "age code", "men", 2020, 4)
        for rank, level in enumerate(levels)
    ]
    assert by_county["occupation"].null_count() == 0
    assert {path.stem for path in stage.RAW_DIR.iterdir()} == set(ALL_TABLES)
    assert "SCB table NEW" in capsys.readouterr().out


@pytest.mark.parametrize("name", ALL_TABLES)
def test_stage_stops_without_a_table(
    name: str,
    outputs: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every table is needed, so nothing is written without it."""
    fake_downloads(monkeypatch, broken=ALL_TABLES[name])

    with pytest.raises(ConnectionError):
        stage.run_scb()

    assert not any(path.exists() for path in outputs)

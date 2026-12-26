"""Tests for the typed schema and its JSON export."""

import json
import sys
from pathlib import Path

import polars as pl
import pytest

import export_schema
from schema import COLUMNS, DOMAINS, SCHEMA, domain_columns


def test_column_names_are_unique() -> None:
    """No column is defined twice."""
    assert len({column.name for column in COLUMNS}) == len(COLUMNS)


def test_every_domain_contributes_five_columns() -> None:
    """Scores, percentiles and level exist for each DAIOE domain."""
    assert len(COLUMNS) == 7 + 8 + 5 * len(DOMAINS) + 2
    for domain in DOMAINS:
        assert len(domain_columns(domain)) == 5


def test_bounds_are_ordered() -> None:
    """Every value range has its minimum below its maximum."""
    for column in COLUMNS:
        if column.minimum is not None and column.maximum is not None:
            assert column.minimum < column.maximum


def test_schema_maps_names_to_dtypes() -> None:
    """SCHEMA gives the polars dtype of a column."""
    assert SCHEMA["year"] == pl.Int64
    assert SCHEMA["daioe_genai_Level_Exposure"] == pl.Int8
    assert SCHEMA["pctl_daioe_genai_wavg"] == pl.Float64


def test_only_scores_and_changes_are_nullable() -> None:
    """Counts, coordinates and keys must always have a value."""
    required = {c.name for c in COLUMNS if not c.nullable}
    assert {"emp_count", "weight_sum", "county_lat", "county_lon", "year"} <= required
    assert not any(name.startswith(("daioe_", "pctl_", "chg_")) for name in required)


def test_schema_json_round_trips(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The command writes the document with every column and rule."""
    target = tmp_path / "schema.json"
    monkeypatch.setattr(sys, "argv", ["export_schema.py", "--output", str(target)])
    export_schema.main()
    document = json.loads(target.read_text())
    assert document == export_schema.build_document()
    assert [c["name"] for c in document["columns"]] == [c.name for c in COLUMNS]
    assert document["rules"]["counties"] == 21
    year = next(c for c in document["columns"] if c["name"] == "year")
    assert year["dtype"] == "Int64"
    assert year["nullable"] is False

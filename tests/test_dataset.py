"""The tracked dataset has every column the app's controls ask for."""

import polars as pl
import pytest

from src.config import PATHS, TAXONOMY

pytestmark = pytest.mark.skipif(
    not PATHS.dataset.exists(), reason="tracked dataset not present"
)


@pytest.fixture(scope="module")
def dataset() -> pl.DataFrame:
    return pl.read_parquet(PATHS.dataset)


@pytest.mark.parametrize("subindex", list(TAXONOMY.subindices))
def test_every_subindex_has_its_columns(dataset: pl.DataFrame, subindex: str) -> None:
    assert f"daioe_{subindex}_wavg" in dataset.columns
    assert f"daioe_{subindex}_Level_Exposure" in dataset.columns

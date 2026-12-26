"""Tests for daioe.stage."""

from pathlib import Path

import polars as pl
import pytest

from daioe import stage

FRONT = ["level", "ssyk_code", "occupation"]
CHANGES = [f"{kind}_{n}y" for kind in ("chg", "pct_chg") for n in (1, 3, 5)]
SCORES = [
    "weight_sum",
    "daioe_x_avg",
    "daioe_x_wavg",
    "pctl_daioe_x_avg",
    "pctl_daioe_x_wavg",
    "daioe_x_Level_Exposure",
]


def employment(
    dimension: str, counts: dict[str, tuple[str, int]], years: list[int]
) -> pl.LazyFrame:
    """Build SSYK4 and SSYK3 counts, with rows in the reverse of the final order."""
    ssyk4 = pl.LazyFrame(
        [
            ("SSYK4", code, f"Job {code}", value, "men", year, count)
            for code, (value, count) in counts.items()
            for year in years
        ],
        schema=[*FRONT, dimension, "sex", "year", "value"],
        orient="row",
    )
    ssyk3 = ssyk4.with_columns(
        pl.lit("SSYK3").alias("level"),
        pl.col("ssyk_code").str.slice(0, 3),
        pl.lit("Group").alias("occupation"),
    )
    keys = ["level", "ssyk_code", dimension, "sex", "year"]
    return pl.concat([ssyk4, ssyk3]).sort(keys, descending=True)


def regional(years: list[int]) -> pl.LazyFrame:
    """Build regional counts: 30 and 10 workers in group 251, 5 in the military."""
    counts = {"2511": ("01", 30), "2512": ("03", 10), "0110": ("01", 5)}
    return employment("county_code", counts, years)


def national_age(years: list[int]) -> pl.LazyFrame:
    """Build age counts that give group 251 other weights than the regional ones."""
    counts = {"2511": ("16-24", 10), "2512": ("25-29", 30), "0110": ("16-24", 5)}
    return employment("age", counts, years)


@pytest.fixture
def daioe_lf() -> pl.LazyFrame:
    """Scores for 2022 and 2023, without one for the military."""
    return pl.LazyFrame(
        {
            "ssyk2012_4": ["0110 Officers", "2511 Analysts", "2512 Developers"] * 2,
            "year": [2022] * 3 + [2023] * 3,
            "daioe_x": [None, 1.0, 3.0, None, 2.0, 6.0],
        },
    )


def test_datasets_have_fixed_columns_and_row_order(daioe_lf: pl.LazyFrame) -> None:
    """Rows follow the sort key and keep the military; scores are at the end."""
    years = [2022, 2023]
    outputs = stage.build_datasets(daioe_lf, regional(years), national_age(years))

    for lf, dimension in zip(outputs, ("county_code", "age"), strict=True):
        out = lf.collect()
        front = [*FRONT, dimension, "sex", "year", "emp_count"]
        assert out.columns == front + CHANGES + SCORES
        rows = out.select("level", "ssyk_code", dimension, "sex", "year").rows()
        assert rows == sorted(rows)
        assert len(rows) == 12
        military = out.filter(pl.col("ssyk_code") == "0110")
        assert military["emp_count"].to_list() == [5, 5]
        assert military["daioe_x_wavg"].to_list() == [None, None]


def test_employment_missing_from_daioe_is_kept(daioe_lf: pl.LazyFrame) -> None:
    """An occupation that DAIOE does not list keeps its rows, with null scores."""
    unlisted = employment("county_code", {"9629": ("01", 7)}, [2022])
    regional_lf = pl.concat([regional([2022]), unlisted])

    out, _ = stage.build_datasets(daioe_lf, regional_lf, national_age([2022]))

    rows = out.filter(pl.col("ssyk_code") == "9629").collect()
    assert rows.select("emp_count", "weight_sum", "daioe_x_avg").rows() == [
        (7, None, None)
    ]


def test_regional_employment_weights_both_datasets(daioe_lf: pl.LazyFrame) -> None:
    """The age data have other counts, but an occupation's scores are the same."""
    outputs = stage.build_datasets(daioe_lf, regional([2022]), national_age([2022]))

    for lf in outputs:
        group = lf.filter(pl.col("ssyk_code") == "251").collect()
        assert group["weight_sum"].to_list() == [40, 40]
        assert group["daioe_x_wavg"].to_list() == pytest.approx([1.5, 1.5])


@pytest.mark.parametrize(
    ("regional_last", "age_last"), [(2024, 2025), (2025, 2024), (2022, 2024)]
)
def test_each_dataset_keeps_its_own_years(
    daioe_lf: pl.LazyFrame, regional_last: int, age_last: int
) -> None:
    """Every year has scores and no years are added when the tables end apart."""
    regional_years = list(range(2022, regional_last + 1))
    age_years = list(range(2022, age_last + 1))

    outputs = stage.build_datasets(
        daioe_lf, regional(regional_years), national_age(age_years)
    )

    simple = {2022: 1.0, 2023: 2.0, 2024: 2.0, 2025: 2.0}
    weights = {year: 30 if year <= regional_last else 0 for year in simple}
    for lf, years in zip(outputs, (regional_years, age_years), strict=True):
        out = lf.filter(pl.col("ssyk_code") == "2511").collect()
        assert out["year"].to_list() == years
        assert out["daioe_x_avg"].to_list() == [simple[year] for year in years]
        # Without regional employment there is nothing to weight by.
        assert out["weight_sum"].to_list() == [weights[year] for year in years]
        assert out["daioe_x_wavg"].to_list() == [
            simple[year] if weights[year] else None for year in years
        ]


def test_run_daioe_writes_each_dataset_to_its_own_file(
    daioe_lf: pl.LazyFrame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stage reads the three sources and creates the output folder."""
    inputs = {
        "DAIOE_SOURCE": daioe_lf,
        "SCB_REGIONAL": regional([2022, 2023]),
        "SCB_NATIONAL_AGE": national_age([2022, 2023]),
    }
    for name, lf in inputs.items():
        path = tmp_path / f"{name}.parquet"
        lf.sink_parquet(path)
        monkeypatch.setattr(stage, name, path)
    for name in ("DAIOE_REGIONAL", "NATIONAL_AGE"):
        monkeypatch.setattr(stage, name, tmp_path / "data" / f"{name}.parquet")

    stage.run_daioe()

    written = tmp_path / "data"
    assert "county_code" in pl.read_parquet_schema(written / "DAIOE_REGIONAL.parquet")
    assert "age" in pl.read_parquet_schema(written / "NATIONAL_AGE.parquet")

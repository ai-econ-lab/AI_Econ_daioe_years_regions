"""Tests for the changelog in the release notes."""

import polars as pl
import pytest

from changelog import changelog

OLD = pl.DataFrame(
    {
        "ssyk_code": ["1", "2", "1", "2"],
        "year": [2023, 2023, 2024, 2024],
        "count": [10, 20, 30, None],
        "chg_1y": [None, None, 20.0, None],
        "daioe_genai_avg": [0.5, None, 0.7, float("nan")],
    }
)


def test_same_data_has_no_changes() -> None:
    """Float noise, missing values and row order are not changes."""
    noisy = OLD.with_columns(pl.col("daioe_genai_avg") * (1 + 1e-15)).reverse()
    assert changelog(noisy, OLD).startswith("- No values changed")


def test_new_and_removed_years() -> None:
    """A year that only one version has is named, without its rows."""
    assert changelog(OLD, OLD.filter(year=2023)) == "- **New years:** 2024."
    assert changelog(OLD.filter(year=2023), OLD) == "- **Removed years:** 2024."


def test_removed_rows_in_a_year_that_stays() -> None:
    """Rows that disappear from a remaining year are counted."""
    assert changelog(OLD.head(3), OLD) == "- **Removed rows in other years:** 1."


@pytest.mark.parametrize(
    ("column", "value", "title"),
    [
        ("count", 31, "Employment"),
        ("chg_1y", None, "Employment changes"),
        ("daioe_genai_avg", 0.8, "AI exposure"),
    ],
)
def test_revised_values(column: str, value: float | None, title: str) -> None:
    """A revised value, or one that is now missing, is counted in its group."""
    changed = (pl.col("ssyk_code") == "1") & (pl.col("year") == 2024)
    new = OLD.with_columns(
        pl.when(changed).then(pl.lit(value)).otherwise(column).alias(column)
    )
    line = f"- **{title}:** 1 revised row (`{column}`), for 2024."
    assert changelog(new, OLD) == line


def test_columns() -> None:
    """New, removed and retyped columns are named."""
    new = OLD.drop("chg_1y").with_columns(
        pl.col("count").cast(pl.Float64), emp_total=pl.lit(1)
    )
    assert changelog(new, OLD).splitlines() == [
        "- **New columns:** `emp_total`.",
        "- **Removed columns:** `chg_1y`.",
        "- **Changed column types:** `count` (Int64 to Float64).",
    ]


def test_months_are_named_in_order() -> None:
    """Monthly data name the new months in the order of the data."""
    new = pl.DataFrame(
        {
            "code_1": ["1"] * 3,
            "year": [2026] * 3,
            "month": ["2026-Sep", "2026-Oct", "2026-Nov"],
            "emp_count": [1.0, 2.0, 3.0],
        }
    )
    assert changelog(new, new.head(1)) == "- **New months:** 2026-Oct, 2026-Nov."


def test_repeated_rows_are_reported() -> None:
    """Rows that cannot be matched do not stop the release."""
    assert "one to one" in changelog(pl.concat([OLD, OLD]), OLD)

"""Tests for daioe.sources."""

import polars as pl
from polars.testing import assert_frame_equal

from daioe.sources import derive_ssyk_codes, extend_daioe_years


def test_derive_ssyk_codes_splits_codes_and_drops_early_years() -> None:
    """Codes are cut to 1-4 digits and years before SSYK2012 are removed."""
    daioe_lf = pl.LazyFrame(
        {
            "ssyk2012_4": ["0110 Officers", "0110 Officers"],
            "ssyk2012_1": ["0 Armed forces", "0 Armed forces"],
            "year": [2013, 2014],
            "daioe_genai": [1.0, 2.0],
        },
    )

    expected = pl.DataFrame(
        {
            "year": [2014],
            "daioe_genai": [2.0],
            "code_1": ["0"],
            "code_2": ["01"],
            "code_3": ["011"],
            "code_4": ["0110"],
        },
    )
    assert_frame_equal(derive_ssyk_codes(daioe_lf).collect(), expected)


def test_derive_ssyk_codes_turns_nan_scores_into_null() -> None:
    """An unscored occupation may arrive as NaN and must leave as null."""
    daioe_lf = pl.LazyFrame(
        {
            "ssyk2012_4": ["1111 Legislators"],
            "year": [2014],
            "daioe_genai": [float("nan")],
        },
    )

    assert derive_ssyk_codes(daioe_lf).collect()["daioe_genai"].to_list() == [None]


def test_extend_daioe_years_repeats_the_latest_scores() -> None:
    """Every occupation's latest scores fill the years up to the last one."""
    daioe_lf = pl.LazyFrame(
        {
            "code_4": ["2511", "2511", "2512"],
            "year": [2022, 2023, 2023],
            "daioe_genai": [1.0, 2.0, 3.0],
        },
    )

    out = extend_daioe_years(daioe_lf, 2025).sort("code_4", "year").collect()

    assert out.rows() == [
        ("2511", 2022, 1.0),
        ("2511", 2023, 2.0),
        ("2511", 2024, 2.0),
        ("2511", 2025, 2.0),
        ("2512", 2023, 3.0),
        ("2512", 2024, 3.0),
        ("2512", 2025, 3.0),
    ]


def test_extend_daioe_years_changes_nothing_when_covered() -> None:
    """Years after the last one needed stay, and none are added."""
    daioe_lf = pl.LazyFrame({"year": [2022, 2023], "daioe_genai": [1.0, 2.0]})

    for last_year in (2022, 2023):
        out = extend_daioe_years(daioe_lf, last_year)
        assert_frame_equal(out.collect(), daioe_lf.collect())

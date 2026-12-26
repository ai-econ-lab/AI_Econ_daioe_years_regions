"""
DAIOE stage: add AI exposure scores to the two SCB employment tables.

Computes one exposure table by occupation and year, then joins it to the regional
table (by county) and to the national age table, so an occupation has the same
scores in both.
"""

import polars as pl

from common import DAIOE_REGIONAL, NATIONAL_AGE, SCB_NATIONAL_AGE, SCB_REGIONAL, log
from daioe.config import DAIOE_SOURCE, NATIONAL_AGE_SORT_KEY, REGIONAL_SORT_KEY
from daioe.employment import build_ssyk4_weights, compute_changes
from daioe.exposure import build_exposure
from daioe.sources import derive_ssyk_codes, extend_daioe_years


def add_exposure(
    scb_lf: pl.LazyFrame, exposure_lf: pl.LazyFrame, sort_key: list[str]
) -> pl.LazyFrame:
    """
    Combine employment, its changes and the exposure scores in a fixed row order.

    Parameters
    ----------
    scb_lf : pl.LazyFrame
        SCB employment, regional or by age.
    exposure_lf : pl.LazyFrame
        Exposure table from ``build_exposure``.
    sort_key : list[str]
        Columns that identify a row, in sort order.

    Returns
    -------
    pl.LazyFrame
        Every SCB row, with null scores where DAIOE has none.

    """
    return (
        compute_changes(scb_lf)
        .join(
            exposure_lf,
            on=["year", "ssyk_code", "level"],
            how="left",
            validate="m:1",
        )
        .sort(sort_key)
    )


def build_datasets(
    daioe_lf: pl.LazyFrame, regional_lf: pl.LazyFrame, national_age_lf: pl.LazyFrame
) -> tuple[pl.LazyFrame, pl.LazyFrame]:
    """
    Build the regional and the national age dataset from the sources.

    Parameters
    ----------
    daioe_lf : pl.LazyFrame
        DAIOE source.
    regional_lf : pl.LazyFrame
        SCB employment by occupation, county and sex.
    national_age_lf : pl.LazyFrame
        SCB employment by occupation, age and sex.

    Returns
    -------
    tuple[pl.LazyFrame, pl.LazyFrame]
        The regional and the national age dataset.

    """
    # Scores are ranked within each year, so years that only one table has do not
    # affect the other: the join leaves them out.
    last_year: int = (
        pl.concat([regional_lf.select("year"), national_age_lf.select("year")])
        .max()
        .collect()
        .item()
    )
    scores_lf = extend_daioe_years(derive_ssyk_codes(daioe_lf), last_year)

    # The regional counts weight both datasets. The SCB age table differs from
    # them by a few workers, which would give an occupation two sets of scores.
    weights_lf = build_ssyk4_weights(regional_lf)
    exposure_lf = build_exposure(scores_lf, weights_lf).collect().lazy()
    log("DAIOE aggregated to SSYK1-4.")

    return (
        add_exposure(regional_lf, exposure_lf, REGIONAL_SORT_KEY),
        add_exposure(national_age_lf, exposure_lf, NATIONAL_AGE_SORT_KEY),
    )


def run_daioe() -> None:
    """Build and save both datasets from the SCB stage's files."""
    log("=== DAIOE stage ===")
    regional_lf, national_age_lf = build_datasets(
        pl.scan_parquet(DAIOE_SOURCE),
        pl.scan_parquet(SCB_REGIONAL),
        pl.scan_parquet(SCB_NATIONAL_AGE),
    )
    for dataset_lf, path in (
        (regional_lf, DAIOE_REGIONAL),
        (national_age_lf, NATIONAL_AGE),
    ):
        dataset_lf.sink_parquet(path, mkdir=True)
        log(f"Saved: {path}")

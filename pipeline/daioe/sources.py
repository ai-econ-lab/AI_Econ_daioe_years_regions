"""Prepare the DAIOE scores: SSYK codes and year coverage."""

import polars as pl
import polars.selectors as cs

from common import log
from daioe.config import SSYK12_START_YEAR


def derive_ssyk_codes(daioe_lf: pl.LazyFrame) -> pl.LazyFrame:
    """
    Derive the 1-4 digit SSYK codes and keep the SSYK2012 years.

    Parameters
    ----------
    daioe_lf : pl.LazyFrame
        DAIOE source with ``ssyk2012_4`` ("2511 Analysts"), ``year`` and scores.

    Returns
    -------
    pl.LazyFrame
        Scores with ``code_1`` to ``code_4`` in place of the ``ssyk2012`` columns.

    """
    return (
        # Unscored occupations must be null. NaN would spread through every mean
        # and rank as the highest score.
        daioe_lf.with_columns((cs.starts_with("daioe_") & cs.float()).fill_nan(None))
        .with_columns(
            pl.col("ssyk2012_4").str.slice(0, digits).alias(f"code_{digits}")
            for digits in range(1, 5)
        )
        .drop(cs.starts_with("ssyk2012"))
        .filter(pl.col("year") >= SSYK12_START_YEAR)
    )


def extend_daioe_years(daioe_lf: pl.LazyFrame, last_year: int) -> pl.LazyFrame:
    """
    Repeat the latest DAIOE scores for each later year up to ``last_year``.

    SCB often has more recent years than DAIOE.

    Parameters
    ----------
    daioe_lf : pl.LazyFrame
        DAIOE scores by ``year``.
    last_year : int
        Latest year that needs scores.

    Returns
    -------
    pl.LazyFrame
        The scores through ``last_year``, unchanged if they already cover it.

    """
    daioe_max: int = daioe_lf.select(pl.max("year")).collect().item()
    missing_years = list(range(daioe_max + 1, last_year + 1))
    if not missing_years:
        return daioe_lf

    log(f"Extend DAIOE: carrying {daioe_max} scores forward to cover {missing_years}")
    extension = (
        daioe_lf.filter(pl.col("year") == daioe_max)
        .drop("year")
        .join(pl.LazyFrame({"year": missing_years}), how="cross")
        .select(daioe_lf.collect_schema().names())
    )
    return pl.concat([daioe_lf, extension], how="vertical")

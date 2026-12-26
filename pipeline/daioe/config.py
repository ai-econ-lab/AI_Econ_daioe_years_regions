"""DAIOE stage settings: data source, exposure levels and row order."""

# joseph-data/07_translate_ssyk was renamed and transferred; it is now
# ai-econ-lab/daioe_translations. Read from its main branch, so every run uses
# the latest DAIOE scores.
DAIOE_SOURCE: str = (
    "https://raw.githubusercontent.com/ai-econ-lab/daioe_translations/main/"
    "03_translated_files/daioe_ssyk2012_translated.parquet"
)

# First year of SSYK2012 publication.
SSYK12_START_YEAR: int = 2014

# Upper percentile bounds of exposure levels 1-4; level 5 is everything above.
QUINTILE_BOUNDS: tuple[int, int, int, int] = (20, 40, 60, 80)

# A fixed row order gives identical data identical bytes. Group-bys and joins do
# not guarantee an order, so without it every run would look like a data change.
REGIONAL_SORT_KEY: list[str] = ["level", "ssyk_code", "county_code", "sex", "year"]
NATIONAL_AGE_SORT_KEY: list[str] = ["level", "ssyk_code", "age", "sex", "year"]

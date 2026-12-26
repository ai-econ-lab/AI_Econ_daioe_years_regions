"""SCB constants: file locations, tables, dropped codes and column groups."""

from pathlib import Path

from common import DATA_DIR

RAW_DIR: Path = DATA_DIR / "raw"
NAMES_PATH: Path = Path(__file__).resolve().parent / "structure_ssyk12.csv"

# Language and folder path of a table in SCB's database.
TableSpec = tuple[str, str, str, str, str]

# SSYK 2012 tables, newest first. The order decides which table wins for
# years that appear in more than one (2020 and 2021).
REGIONAL_TABLES: dict[str, TableSpec] = {
    "regional_20_to_24": ("en", "AM", "AM0208", "AM0208M", "YREG60BAS"),
    "regional_19_to_21": ("en", "AM", "AM0208", "AM0208M", "YREG60N"),
    "regional_14_to_18": ("en", "AM", "AM0208", "AM0208M", "YREG60"),
}
# SCB crosses age with 4-digit occupation only for the whole country, so age
# cannot be a column of the regional dataset.
NATIONAL_AGE_TABLES: dict[str, TableSpec] = {
    "national_age_20_to_24": ("en", "AM", "AM0208", "AM0208E", "YREG51BAS"),
    "national_age_19_to_21": ("en", "AM", "AM0208", "AM0208E", "YREG51N"),
    "national_age_14_to_18": ("en", "AM", "AM0208", "AM0208E", "YREG51"),
}

# SCB's codes for "occupations unidentifiable" and for a missing occupation.
DROPPED_CODES: list[str] = ["0002", "0000"]
# A total among them would count everyone twice.
SEXES: set[str] = {"men", "women"}
SSYK_DIGITS: tuple[int, ...] = (4, 3, 2, 1)

# Columns that identify a row of a downloaded table, also its sort order.
REGIONAL_KEYS: list[str] = ["code", "county_code", "sex", "year"]
NATIONAL_AGE_KEYS: list[str] = ["code", "age", "sex", "year"]

# Columns kept next to the occupation in the outputs.
REGIONAL_DIMS: list[str] = ["county_code", "county", "sex", "year"]
NATIONAL_AGE_DIMS: list[str] = ["age", "sex", "year"]

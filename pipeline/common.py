"""What all stages share: timestamped console logging and data paths."""

from datetime import UTC, datetime
from pathlib import Path

PIPELINE_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = PIPELINE_DIR / "data"

# Written by the SCB stage and read by the DAIOE stage.
SCB_REGIONAL: Path = DATA_DIR / "processed" / "ssyk12_aggregated_ssyk4_to_ssyk1.parquet"
SCB_NATIONAL_AGE: Path = (
    DATA_DIR / "processed" / "ssyk12_national_age_aggregated_ssyk4_to_ssyk1.parquet"
)

# Written by the DAIOE stage and read by the geo stage.
DAIOE_REGIONAL: Path = DATA_DIR / "daioe_scb_years_all_levels.parquet"

# The published files. The workflow checks the dataset before it replaces the
# app's copy in the root data/ folder.
DATASET: Path = DATA_DIR / "daioe_scb_years_all_levels_geo.parquet"
NATIONAL_AGE: Path = DATA_DIR / "daioe_scb_national_age.parquet"
SCHEMA_JSON: Path = DATA_DIR / "schema.json"

# The app's tracked data.
APP_DATA_DIR: Path = PIPELINE_DIR.parent / "data"


def log(msg: str) -> None:
    """Print a message with a UTC timestamp."""
    print(f"[{datetime.now(tz=UTC).isoformat(timespec='seconds')}] {msg}")

"""Data pipeline for the app's dataset.

Runs the SCB stage, which downloads employment, the DAIOE stage, which adds the
AI exposure scores, and the geo stage, which adds the county coordinates. Writes
the regional dataset, the national age dataset and the schema to data/.

Run:
    uv run python main.py
"""

import export_schema
from daioe.stage import run_daioe
from geo.stage import run_geo
from scb.stage import run_scb


def main() -> None:
    """Run all stages in order and describe the result."""
    run_scb()
    run_daioe()
    run_geo()
    export_schema.write_schema()


if __name__ == "__main__":
    main()

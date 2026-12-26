"""Write the dataset schema as JSON, for publishing next to the parquet.

Users of the dataset get the same definition that validate.py enforces.

Usage, from pipeline/:
    uv run python export_schema.py
    uv run python export_schema.py --output schema.json
"""

import argparse
import json
from pathlib import Path
from typing import Any

from checks import EXPECTED_COUNTIES, EXPECTED_LEVELS, EXPECTED_SEXES, KEY
from common import DATASET, SCHEMA_JSON
from schema import COLUMNS


def build_document() -> dict[str, Any]:
    """Return the schema and dataset level rules as a JSON serializable dict."""
    return {
        "dataset": DATASET.name,
        "rules": {
            "key": list(KEY),
            "levels": sorted(EXPECTED_LEVELS),
            "counties": EXPECTED_COUNTIES,
            "sexes": EXPECTED_SEXES,
        },
        "columns": [
            {
                "name": column.name,
                "dtype": str(column.dtype),
                "nullable": column.nullable,
                "minimum": column.minimum,
                "maximum": column.maximum,
                "description": column.description,
            }
            for column in COLUMNS
        ],
    }


def render() -> str:
    """Return the schema document as stable, indented JSON text."""
    return json.dumps(build_document(), indent=2, ensure_ascii=False) + "\n"


def write_schema(path: Path = SCHEMA_JSON) -> None:
    """Write the schema JSON to a path, creating its folder if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(), encoding="utf-8")
    print(f"Wrote {path}")


def main() -> None:
    """Write the schema JSON to the chosen path."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument(
        "--output",
        type=Path,
        default=SCHEMA_JSON,
        help="Where to write the schema JSON.",
    )
    write_schema(parser.parse_args().output)


if __name__ == "__main__":
    main()

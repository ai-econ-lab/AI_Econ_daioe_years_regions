"""Describe how a dataset differs from an earlier version, for the release notes."""

import argparse
from pathlib import Path

import polars as pl

KEYS = ("level", "ssyk_code", "code_1", "county_code", "age", "sex", "year", "month")
# The first matching prefix decides which line of the changelog a column is in.
GROUPS = {
    "Employment": ("emp_", "count"),
    "Employment changes": ("chg_", "pct_chg_"),
    "AI exposure": ("daioe_", "pctl_daioe_"),
    "Other columns": ("",),
}
# Ignores float noise: a rerun can change the last bit of an average.
TOLERANCE = 1e-12
MAX_LISTED = 6


def listed(values: list) -> str:
    """Join a few values with commas, or shorten many to a range."""
    if len(values) > MAX_LISTED:
        return f"{values[0]} to {values[-1]} ({len(values)} in total)"
    return ", ".join(str(value) for value in values)


def changed(column: str, dtype: pl.DataType) -> pl.Expr:
    """Mark rows where a column differs between the joined versions."""
    old, new = pl.col(f"{column}_old"), pl.col(column)
    if not dtype.is_float():
        return new.ne_missing(old)
    close = new.is_close(
        old, abs_tol=TOLERANCE, rel_tol=TOLERANCE, nans_equal=True
    ).fill_null(False)
    return ~(close | (new.is_null() & old.is_null()))


def column_changes(new: pl.DataFrame, old: pl.DataFrame) -> list[str]:
    """List the columns that were added, removed or given another type."""
    added = [f"`{name}`" for name in new.columns if name not in old.columns]
    removed = [f"`{name}`" for name in old.columns if name not in new.columns]
    retyped = [
        f"`{name}` ({old.schema[name]} to {dtype})"
        for name, dtype in new.schema.items()
        if name in old.columns and old.schema[name] != dtype
    ]
    lines = {
        "New columns": added,
        "Removed columns": removed,
        "Changed column types": retyped,
    }
    return [f"- **{title}:** {', '.join(v)}." for title, v in lines.items() if v]


def row_changes(
    new: pl.DataFrame, old: pl.DataFrame, keys: list[str], period: str
) -> list[str]:
    """List the periods and rows that were added or removed."""
    lines = []
    for title, left, right in (("New", new, old), ("Removed", old, new)):
        rows = left.join(right, on=keys, how="anti")
        periods = left.join(right, on=period, how="anti")
        names = periods[period].unique(maintain_order=True).to_list()
        if names:
            lines.append(f"- **{title} {period}s:** {listed(names)}.")
        if other := rows.height - periods.height:
            lines.append(f"- **{title} rows in other {period}s:** {other:,}.")
    return lines


def value_changes(
    new: pl.DataFrame, old: pl.DataFrame, keys: list[str], period: str
) -> list[str]:
    """Count the changed rows for each group of columns."""
    both = new.join(old, on=keys, suffix="_old", validate="1:1", maintain_order="left")
    groups: dict[str, list[str]] = {title: [] for title in GROUPS}
    for name, dtype in new.schema.items():
        if name in keys or old.schema.get(name) != dtype:
            continue
        title = next(t for t, prefixes in GROUPS.items() if name.startswith(prefixes))
        groups[title].append(name)
    lines = []
    for title, names in groups.items():
        differs = {name: both.filter(changed(name, new.schema[name])) for name in names}
        differs = {name: rows for name, rows in differs.items() if rows.height}
        if not differs:
            continue
        rows = both.filter(
            pl.any_horizontal(changed(name, new.schema[name]) for name in differs)
        )
        periods = rows[period].unique(maintain_order=True).to_list()
        columns = (
            f"{len(differs)} columns"
            if len(differs) > MAX_LISTED
            else ", ".join(f"`{name}`" for name in differs)
        )
        lines.append(
            f"- **{title}:** {rows.height:,} revised row{'s'[: rows.height != 1]} "
            f"({columns}), "
            f"for {listed(sorted(periods) if period == 'year' else periods)}."
        )
    return lines


def changelog(new: pl.DataFrame, old: pl.DataFrame) -> str:
    """Return the changes from old to new as a Markdown list."""
    lines = column_changes(new, old)
    keys = [key for key in KEYS if key in new.columns and key in old.columns]
    if any(frame.select(keys).is_duplicated().any() for frame in (new, old)):
        lines.append("- The rows cannot be matched one to one with that version.")
    else:
        period = "month" if "month" in keys else "year"
        lines += row_changes(new, old, keys, period)
        lines += value_changes(new, old, keys, period)
    return "\n".join(lines or ["- No values changed, only the order or format."])


def main() -> None:
    """Print the changelog for two parquet files."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new", type=Path)
    parser.add_argument("old", type=Path)
    args = parser.parse_args()
    print(changelog(pl.read_parquet(args.new), pl.read_parquet(args.old)))


if __name__ == "__main__":
    main()

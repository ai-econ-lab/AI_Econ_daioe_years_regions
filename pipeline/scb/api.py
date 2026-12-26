"""Shared helpers for downloading tables from the SCB API."""

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import polars as pl
from pyscbwrapper import SCB

from common import log
from scb.config import DROPPED_CODES, SEXES, TableSpec


def warn_on_unfetched_tables(tables: dict[str, TableSpec]) -> None:
    """
    Warn about tables in SCB's folder that the pipeline does not fetch.

    SCB has given newer years a new table ID before, so an unknown ID may mean
    that the pipeline is missing years. Under GitHub Actions the warning is also
    an annotation, which shows on the run summary.

    Parameters
    ----------
    tables : dict[str, TableSpec]
        The fetched tables by name, all from the same SCB folder.

    """
    specs = list(tables.values())
    fetched = {spec[-1] for spec in specs}
    for item in SCB(*specs[0][:-1]).info():
        if item["type"] == "t" and item["id"] not in fetched:
            message = (
                f"SCB table {item['id']} ({item['text']}, updated "
                f"{item['updated']}) is not fetched; check whether it has newer "
                "years and add it to scb/config.py"
            )
            log(f"WARNING: {message}")
            if os.environ.get("GITHUB_ACTIONS"):
                print(f"::warning title=New SCB table::{message}")


def find_key(variables: dict[str, dict[str, str]], needle: str) -> str:
    """Return the first SCB variable name containing ``needle``, ignoring case."""
    for name in variables:
        if needle.lower() in name.lower():
            return name
    msg = f"No SCB variable contains '{needle}'. Variables: {list(variables)}"
    raise KeyError(msg)


def fetch_table(
    spec: TableSpec,
    dimension: str,
    label_suffix: str = "",
) -> pl.DataFrame:
    """
    Download one SCB table by occupation, one more dimension, sex and year.

    Variables left out of the query, such as education, come back as totals.

    Parameters
    ----------
    spec : TableSpec
        Language and folder path of the table in SCB's database.
    dimension : str
        Part of the name of the extra variable, such as ``"region"``.
    label_suffix : str
        Only fetch values of the extra variable whose label ends with this.

    Returns
    -------
    pl.DataFrame
        Columns ``code``, ``occupation``, ``dimension_code``,
        ``dimension_label``, ``sex``, ``year`` and ``value``. ``value`` is null
        where SCB publishes no number.

    Raises
    ------
    RuntimeError
        If no label ends with ``label_suffix``, the sexes are not men and women,
        or SCB sends no rows.

    """
    scb = SCB(*spec)
    # Label of every code, by variable name.
    variables: dict[str, dict[str, str]] = {
        item["text"]: dict(zip(item["values"], item["valueTexts"], strict=True))
        for item in scb.info()["variables"]
    }
    occupation, extra, sex, year, observations = (
        find_key(variables, name)
        for name in ("occupation", dimension, "sex", "year", "observations")
    )
    extra_labels = {
        code: label
        for code, label in variables[extra].items()
        if label.lower().endswith(label_suffix)
    }
    if not extra_labels:
        msg = f"{spec[-1]}: no '{extra}' label ends with '{label_suffix}'"
        raise RuntimeError(msg)

    sexes = set(variables[sex].values())
    if sexes != SEXES:
        msg = f"{spec[-1]}: sexes are {sorted(sexes)}, expected {sorted(SEXES)}"
        raise RuntimeError(msg)

    selection = {
        occupation: list(variables[occupation].values()),
        extra: list(extra_labels.values()),
        sex: list(variables[sex].values()),
        year: list(variables[year].values()),
        observations: list(variables[observations].values())[:1],
    }
    # pyscbwrapper expects variable names without spaces.
    scb.set_query(
        **{name.replace(" ", ""): labels for name, labels in selection.items()},
    )
    response = scb.get_data()
    if not response.get("data"):
        msg = f"{spec[-1]}: SCB returned no data"
        raise RuntimeError(msg)

    # SCB decides the order of the key parts and names them in "columns".
    order = [column["text"] for column in response["columns"]]

    def key_part(name: str) -> pl.Expr:
        """Return the code of one variable from SCB's row key."""
        return pl.col("key").list.get(order.index(name))

    return (
        pl.from_dicts(response["data"])
        .select(
            code=key_part(occupation),
            occupation=key_part(occupation).replace_strict(variables[occupation]),
            dimension_code=key_part(extra),
            dimension_label=key_part(extra).replace_strict(extra_labels),
            sex=key_part(sex).replace_strict(variables[sex]),
            year=key_part(year).cast(pl.Int64),
            # SCB writes ".." for a number it does not publish.
            value=pl.col("values").list.get(0).cast(pl.Int64, strict=False),
        )
        .filter(~pl.col("code").is_in(DROPPED_CODES))
    )


def pull_tables(
    tables: dict[str, TableSpec],
    fetch: Callable[[TableSpec], pl.DataFrame],
) -> dict[str, pl.DataFrame]:
    """
    Download several SCB tables at the same time.

    If any table fails, its error is raised, so the pipeline never continues
    with missing years.

    Parameters
    ----------
    tables : dict[str, TableSpec]
        Table specifications by name.
    fetch : Callable[[TableSpec], pl.DataFrame]
        Downloads and cleans one table.

    Returns
    -------
    dict[str, pl.DataFrame]
        Cleaned tables by name, in the order given.

    """
    with ThreadPoolExecutor(max_workers=len(tables)) as pool:
        frames = dict(zip(tables, pool.map(fetch, tables.values()), strict=True))
    for name, frame in frames.items():
        log(f"Pulled {name}: {frame.height:,} rows")
    return frames

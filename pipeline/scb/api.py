"""Shared helpers for downloading tables from the SCB API."""

import os
import random
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import polars as pl
from pyscbwrapper import SCB

from common import log
from scb.config import DROPPED_CODES, SEXES, TableSpec

# Seconds to wait after each failed try. SCB allows 30 calls per 10 seconds, and
# its refusals can last longer than that.
RETRY_WAITS: tuple[int, ...] = (15, 30, 60)
# Up to this many seconds are added, so parallel downloads do not retry together.
RETRY_JITTER: float = 5


def has_content(reply: Any) -> bool:
    """Tell whether SCB sent a folder list, a table description or table rows."""
    if isinstance(reply, dict):
        return bool(reply.get("variables") or reply.get("data"))
    return isinstance(reply, list) and bool(reply)


def ask_scb(name: str, ask: Callable[[], Any]) -> Any:
    """
    Call the SCB API, and try again after a failure that may pass by itself.

    pyscbwrapper hides the HTTP status. A refused call (429) or a server error
    shows up as a reply that is not JSON, so all bad replies are tried again.

    Parameters
    ----------
    name : str
        Table or folder ID for the messages.
    ask : Callable[[], Any]
        Makes the call and returns SCB's reply. Checks of the data belong
        outside it, because they must fail at once.

    Returns
    -------
    Any
        The first reply with content.

    Raises
    ------
    RuntimeError
        If the last try fails too. The original error is its cause.

    """
    failures = 0
    while True:
        try:
            reply = ask()
            if has_content(reply):
                return reply
            msg = f"reply without content: {str(reply)[:200]}"
            raise ValueError(msg)
        # Connection errors are OSError and bad JSON is ValueError. The wrapper's
        # set_query raises KeyError if the reply has no variables.
        except (OSError, ValueError, KeyError) as error:
            failures += 1
            if failures > len(RETRY_WAITS):
                msg = f"{name}: SCB returned no data after {failures} tries: {error!r}"
                raise RuntimeError(msg) from error
            pause = RETRY_WAITS[failures - 1] + random.uniform(0, RETRY_JITTER)
            log(f"{name}: SCB call failed, next try in {pause:.0f} s: {error!r}")
            time.sleep(pause)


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
    folder = specs[0][:-1]
    for item in ask_scb(folder[-1], SCB(*folder).info):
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
        or SCB sends no usable reply after several tries.

    """
    scb = SCB(*spec)
    description = ask_scb(spec[-1], scb.info)
    # Label of every code, by variable name.
    variables: dict[str, dict[str, str]] = {
        item["text"]: dict(zip(item["values"], item["valueTexts"], strict=True))
        for item in description["variables"]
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
    query = {name.replace(" ", ""): labels for name, labels in selection.items()}

    def download() -> dict[str, Any]:
        """Set the query, which also calls SCB, and download the rows."""
        scb.set_query(**query)
        return scb.get_data()

    response = ask_scb(spec[-1], download)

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

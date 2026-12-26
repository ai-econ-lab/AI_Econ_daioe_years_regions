"""Stand-in for pyscbwrapper's SCB class, with two small tables."""

from itertools import product
from typing import Any

from scb.config import TableSpec

REGIONAL: TableSpec = ("en", "AM", "AM0208", "AM0208M", "REGIONAL")
NATIONAL: TableSpec = ("en", "AM", "AM0208", "AM0208E", "NATIONAL")

OCCUPATION: dict[str, str] = {
    "2512": "Developers",
    "2511": "Analysts",
    "0002": "occupations unidentifiable",
    "0000": "all occupations",
}
SEX: dict[str, str] = {"1": "men", "2": "women"}
OBSERVATIONS: dict[str, str] = {"N1": "Number"}

# Variables of each stand-in table, in the order SCB uses for its row keys.
TABLES: dict[str, dict[str, dict[str, str]]] = {
    "REGIONAL": {
        "region": {
            "00": "Sweden",
            "03": "Uppsala county",
            "01": "Stockholm county",
            "99": "County unknown",
        },
        "occupation (SSYK 2012)": OCCUPATION,
        "sex": SEX,
        "observations": OBSERVATIONS,
        "year": {"2020": "2020", "2021": "2021"},
    },
    "NATIONAL": {
        "occupation (SSYK 2012)": OCCUPATION,
        "level of education SUN 2020": {"1": "primary", "2": "secondary"},
        "age": {"16-24": "16–24 years", "065-69": "65–69 years"},
        "sex": SEX,
        "observations": OBSERVATIONS,
        "year": {"2020": "2020"},
    },
}


class FakeSCB:
    """Mimic pyscbwrapper's SCB class: answer the query that was set."""

    values: dict[tuple[str, ...], str] = {}
    created: list[FakeSCB] = []

    def __init__(self, *spec: str) -> None:
        """Accept a table specification, like the real class."""
        self.variables = TABLES[spec[-1]]
        self.query: dict[str, list[str]] = {}
        self.created.append(self)

    def info(self) -> dict[str, Any]:
        """Return the codes and labels of each variable."""
        return {
            "variables": [
                {"text": name, "values": [*labels], "valueTexts": [*labels.values()]}
                for name, labels in self.variables.items()
            ],
        }

    def set_query(self, **query: list[str]) -> None:
        """Translate the labels in the query to codes, like the real class."""
        self.query = {
            name: [code for code, label in labels.items() if label in query[short]]
            for name, labels in self.variables.items()
            if (short := name.replace(" ", "")) in query
        }

    def get_data(self) -> dict[str, Any]:
        """Return one row per selected combination, zero unless set in values."""
        names = [name for name in self.query if name != "observations"]
        keys = product(*(self.query[name] for name in names))
        return {
            "columns": [{"text": name} for name in [*names, "Number"]],
            "data": [
                {"key": [*key], "values": [self.values.get(key, "0")]} for key in keys
            ],
        }

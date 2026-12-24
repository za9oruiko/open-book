"""Asks back when the answer depends on something the question does not say.

Table A often has several rows for one UN number, and the rows can disagree. Whether to ask is decided
by comparing the rows, not by the model.
"""

import re
from dataclasses import dataclass

import psycopg

from openbook.search import Passage
from openbook.tables import COLUMNS, Substance

UN = re.compile(r"\b(?:UN|Stoffnummer)[\s-]*(?:Nr\.?|Nummer)?\s*(\d{4})\b", re.I)
MASS = re.compile(r"\d\s*(?:t|kg)\b")
GROUP = re.compile(r"\b(?:Verpackungsgruppe|VG|PG)\s*(III|II|I)\b", re.I)

# Words in a question that point to a column of table A. The first match wins.
ASKED = [
    (re.compile(r"\bkegel|\blichte?r?\b|\bbezeichnet\b", re.I), "12"),
    (re.compile(r"begrenzte[nr]? menge", re.I), "7a"),
    (re.compile(r"freigestellte[nr]? menge", re.I), "7b"),
    (re.compile(r"gefahrzettel", re.I), "5"),
    (re.compile(r"sondervorschrift", re.I), "6"),
    (re.compile(r"lüft", re.I), "10"),
    (re.compile(r"ausrüstung|fluchtgerät|atemschutz|gasspürgerät|toximeter", re.I), "9"),
    (re.compile(r"klassifizierungscode", re.I), "3b"),
    (re.compile(r"\bklasse\b", re.I), "3a"),
]

# The heading of each column names the section that explains it. Printed on every page of the tables.
EXPLAINED = {
    "A": {"5": "5.2.2", "6": "3.3", "7a": "3.4", "7b": "3.5.1.2", "9": "8.1.5", "10": "7.1.6", "12": "7.1.5"},
    "C": {"9": "8.1.5", "12": "7.2.5"},  # by the numbers of table A, where these are columns 18 and 19
}


SMALL_QUANTITIES = "1.1.3.6"


@dataclass(frozen=True)
class Missing:
    un: str
    column: str
    detail: str  # what to ask for: "Verpackungsgruppe" or "Benennung"
    values: dict[str, str]  # possible detail -> what the table says for it

    @property
    def question(self) -> str:
        what = COLUMNS["A"][self.column]
        return (
            f"UN {self.un} hat mehrere Einträge in Tabelle A. Für „{what}“ kommt es auf die {self.detail} an."
        )


def substances(db: psycopg.Connection, edition: str, question: str) -> list[Substance]:
    numbers = list(dict.fromkeys(UN.findall(question)))
    rows = db.execute(
        "select source, un, name, page, cells from substance where edition = %s and un = any(%s) order by id",
        [edition, numbers],
    )
    return [Substance(*row) for row in rows]


def column_asked(question: str) -> str | None:
    return next((column for pattern, column in ASKED if pattern.search(question)), None)


def related(question: str, rows: list[Substance]) -> list[str]:
    """The sections that belong to a question about a substance: what the table entry means, and
    for a stated mass the exemption for small quantities."""
    column = column_asked(question)
    tables = sorted({row.table for row in rows})
    sections = [EXPLAINED[table][column] for table in tables if column in EXPLAINED[table]]
    return sections + [SMALL_QUANTITIES] * bool(rows and MASS.search(question))


def missing(question: str, rows: list[Substance]) -> Missing | None:
    """The one detail that would decide between rows that disagree, or nothing."""
    column = column_asked(question)
    numbers = {row.un for row in rows}
    rows = [row for row in rows if row.table == "A"]
    if not column or len(numbers) != 1 or not rows:
        return None
    said = GROUP.search(question)
    if said:
        rows = [row for row in rows if row.cells["4"] == said[1].upper()] or rows
    if len({row.cells[column] for row in rows}) == 1:
        return None
    by_group: dict[str, set[str]] = {}
    for row in rows:
        by_group.setdefault(row.cells["4"], set()).add(row.cells[column])
    if "" not in by_group and len(by_group) > 1 and all(len(values) == 1 for values in by_group.values()):
        return Missing(rows[0].un, column, "Verpackungsgruppe", {g: min(v) for g, v in by_group.items()})
    by_name = {f"{row.name}, {row.cells['4']}".strip(", "): row.cells[column] for row in rows}
    return Missing(rows[0].un, column, "Benennung", by_name)


def as_passage(row: Substance, number: int) -> Passage:
    """A table row in words, so that the model reads values and never a grid."""
    cells = [f"{name}: {row.cells[c]}" for c, name in COLUMNS[row.table].items() if row.cells.get(c)]
    body = f"{row.name}. " + "; ".join(cells) + "."
    label = {"A": "3.2.1 Tabelle A", "C": "3.2.3.2 Tabelle C"}[row.table]
    return Passage(
        -1 - number,
        label,
        f"UN {row.un}, Zeile {number + 1}",
        "",
        "Verzeichnis der gefährlichen Güter",
        body,
        row.page,
    )

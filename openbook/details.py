"""The table rows for the substances in a question, and what to ask back when they disagree.

Table A often has several rows for one UN number. Whether to ask is decided by comparing them, not by
the model.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from itertools import zip_longest

import psycopg

from openbook.check import plain
from openbook.search import OF, Passage
from openbook.tables import COLUMNS, Substance


def _listed(word: str, *items: str) -> re.Pattern[str]:
    """A word with one or more items of the same kind: "UN 1263 und 1203", "Verpackungsgruppe II oder III".

    "UN 1263 und 2000 Liter" is a list of one.
    """
    and_more = r"\s*(?:[,/&+–-]|und|oder|sowie|bis)\s*(?:für\s+)?"
    lists = "|".join(rf"{item}\b(?:{and_more}{item}\b(?!(?<=\d)(?:[.,]\d|{OF})))*" for item in items)
    return re.compile(rf"\b(?:{word})[\s:.-]*({lists})", re.I)


UN = _listed(r"UN(?:[\s-]*(?:Nr|Nummern?))?|Stoffnummern?", r"\d{4}")
GROUP = _listed(r"Verpackungsgruppen?|VG|PG", "I{1,3}", "[1-3]")
MASS = re.compile(r"\d\s*(?:t|kg)\b")
CAPITALS = re.compile(r"[A-ZÄÖÜ]{3,}")  # the tables print the names of substances this way
# The start of a printed name, up to a comma or a small letter: "1,2-DICHLORETHYLEN", "DI-n-BUTYLAMIN".
# "IN LÖSUNG" is none, and "NITROCELLULOSE MIT mindestens 25 Masse-% WASSER" ends before "MIT".
NAME = re.compile(
    r"\s*(?!(?:AUS|IN|OHNE)\s)((?:[a-z]{1,5}-)?[A-ZÄÖÜ\d](?:[^a-zäöüß,]|,(?=\S)|(?<=-)[a-z]{1,4}(?=-))*?)"
    r"(?=,\s|(?:\s+MIT)?\s+[a-zäöüß]|,?\s*$)"
)

# Printed as a name in the tables, but in most questions these words mean something else.
EVERYDAY = re.compile(
    "abfälle|altverpackungen|desensibilisiert|druckluft|fabrikate|farbe|feuerlöscher|gefässe|gegenstände"
    "|gelb|geräte|luft|papier|reste|rettungsmittel|sicherheitseinrichtungen|vorrichtungen|zellen"
)

# "Batterien in Ausrüstungen" does not ask for the equipment.
EQUIPMENT = r"(?<!in )(?<!mit )(?<!als )(?<!hilfe-)ausrüstung|fluchtgerät|atemschutz|gasspürgerät|toximeter"

# Words in a question that point to a column of table A. The first match wins.
ASKED = [
    (re.compile(r"\bkegel|\b(?:signal)?lichte?r?\b|\bbezeichnet\b", re.I), "12"),
    (re.compile(r"begrenzte[nr]? menge", re.I), "7a"),
    (re.compile(r"freigestellte[nr]? menge", re.I), "7b"),
    (re.compile(r"gefahrzettel", re.I), "5"),
    (re.compile(r"sondervorschrift", re.I), "6"),
    (re.compile(r"lüft", re.I), "10"),
    (re.compile(EQUIPMENT, re.I), "9"),
    (re.compile(r"klassifizierungscode", re.I), "3b"),
    (re.compile(r"\bklasse\b", re.I), "3a"),
]

# The heading of each column names the section that explains it. Printed on every page of the tables.
EXPLAINED = {
    "A": {"5": "5.2.2", "6": "3.3", "7a": "3.4", "7b": "3.5.1.2", "9": "8.1.5", "10": "7.1.6", "12": "7.1.5"},
    "C": {"9": "8.1.5", "12": "7.2.5"},  # by the numbers of table A, where these are columns 18 and 19
}


SMALL_QUANTITIES = "1.1.3.6"

# What tells the rows of one UN number apart, in the order in which a person is asked for it.
DETAILS = {
    "die Verpackungsgruppe": lambda row: row.cells["4"] and f"Verpackungsgruppe {row.cells['4']}",
    "den Klassifizierungscode": lambda row: row.cells["3b"] and f"Klassifizierungscode {row.cells['3b']}",
    "die Benennung": lambda row: row.name,
}
# What tells several UN numbers with one name apart. There are four kinds of sulphuric acid. The name of
# UN 2857 ends with "(UN 2672)", which would be a second number in the reply.
NUMBER = {"die UN-Nummer": lambda row: f"UN {row.un} {re.sub(r' \(UN.*', '', row.name)}"}


@dataclass(frozen=True)
class Missing:
    substance: str  # "UN 1170" or a name
    column: str
    detail: str  # one of DETAILS or NUMBER
    choices: dict[str, list[str]]  # "Verpackungsgruppe II" -> what the table says for it

    @property
    def question(self) -> str:
        said = f"{self.substance} hat mehrere Einträge in Tabelle A."
        return f"{said} Für „{COLUMNS['A'][self.column]}“ kommt es auf {self.detail} an."


def _spelled(text: str) -> str:
    """Without capitals, which also turn "ß" into "SS"."""
    return plain(text).replace("ß", "ss")


full_name = cache(_spelled)  # only for the names in the tables


@cache
def names(printed: str) -> frozenset[str]:
    """What people call a substance: "ETHANOL (ETHYLALKOHOL) oder ETHANOL, LÖSUNG" has two names.

    Collective entries end with "N.A.G." and have none.
    """
    if "N.A.G." in printed:
        return frozenset()
    parts = (NAME.match(part) for part in re.split(r"\s+oder\s+|\s\(|\)(?=[\s,]|$)", printed))
    said = {_spelled(part[1]) for part in parts if part and CAPITALS.search(part[1])}
    return frozenset(name for name in said if len(name) > 3 and not EVERYDAY.fullmatch(name))


def called(question: str, printed: Iterable[tuple[str, str]]) -> dict[str, set[str]]:
    """The substances a question calls by name, with their UN numbers.

    "Schwefelsäure, rauchend" is one of them and not "Schwefelsäure" too: the longest name counts. One that
    stands for more than twelve numbers is too general ("Munition").
    """
    said, known, found = _spelled(question), {}, {}
    for un, text in printed:
        for name in names(text) | {full_name(text)}:
            if name in said:
                known.setdefault(name, set()).add(un)
    for name in sorted(known, key=len, reverse=True):
        said, times = re.subn(rf"(?<![\w-]){re.escape(name)}s?(?![\w-])", " ", said)
        if times and len(known[name]) <= 12:
            found[name] = known[name]
    return found


def numbers(text: str) -> list[str]:
    return re.findall(r"\d{4}", " ".join(UN.findall(text)))


def substances(db: psycopg.Connection, edition: str, question: str, options: str = "") -> list[Substance]:
    """The rows for the UN numbers in the text. Without a number, those for the names in the question, if it
    asks for something in the tables."""
    uns = numbers(f"{question}\n{options}")
    if not uns and (column_asked(question) or "verpackungsgruppe" in question.lower()):
        printed = db.execute("select distinct un, name from substance where edition = %s", [edition])
        uns = [un for same in called(question, printed).values() for un in same]
    rows = db.execute(
        "select source, un, name, page, cells from substance where edition = %s and un = any(%s) order by id",
        [edition, uns],
    )
    return [Substance(*row) for row in rows]


def column_asked(question: str) -> str | None:
    return next((column for pattern, column in ASKED if pattern.search(question)), None)


def packing_groups(question: str) -> set[str]:
    """Those the question names: "VG 2" and "Verpackungsgruppen I bis III" too."""
    found = set()
    for listed in GROUP.findall(question):
        groups = [int(g) if g.isdigit() else len(g) for g in re.findall(r"(?i)\b(?:I+|\d)\b", listed)]
        through = re.search(r"(?i)bis|[–-]", listed)
        found.update(range(min(groups), max(groups) + 1) if through else groups)
    return {"I" * group for group in found}


def fitting(question: str, rows: list[Substance]) -> list[Substance]:
    """The rows that agree with everything the question says.

    A name decides if it is the full printed one. "Roherdöl" may mean each of the entries that begin with
    "ROHERDÖL", and "CHLOR" each of two UN numbers.
    """
    groups = packing_groups(question)
    words = set(re.findall(r"[\w.]*\w", question))
    one, said = len({row.un for row in rows}) == 1, _spelled(question)
    named = {row.name for row in rows if full_name(row.name) in said}
    named = {name for name in named if full_name(name) not in names(name) or one and name in question}
    for agrees in (
        lambda row: row.cells["4"] in groups,
        lambda row: row.cells["3b"] in words,
        lambda row: row.name == max(named, key=len, default=""),
    ):
        rows = [row for row in rows if agrees(row)] or rows
    return rows


def related(question: str, rows: list[Substance]) -> list[str]:
    """The sections that belong to a question about a substance: what the table entry means, and
    for a stated mass the exemption for small quantities."""
    column = column_asked(question)
    tables = sorted({row.table for row in rows})
    sections = [EXPLAINED[table][column] for table in tables if column in EXPLAINED[table]]
    return sections + [SMALL_QUANTITIES] * bool(rows and MASS.search(question))


def missing(question: str, rows: list[Substance]) -> Missing | None:
    """The detail that decides between rows that disagree, or nothing."""
    column = column_asked(question)
    if not column or not rows:
        return None
    substance, details = f"UN {rows[0].un}", DETAILS
    if len({row.un for row in rows}) > 1:
        by_name = called(question, ((row.un, row.name) for row in rows))
        if numbers(question) or len(by_name) != 1:
            return None  # several substances, not one with several numbers
        substance, details = next(iter(by_name)).upper(), NUMBER
    rows = fitting(question, [row for row in rows if row.table == "A"])
    if len({row.cells[column] for row in rows}) < 2:
        return None
    gaps = []
    for detail, of in details.items():
        choices: dict[str, list[str]] = {}
        for row in rows:
            values = choices.setdefault(of(row), [])
            if row.cells[column] not in values:
                values.append(row.cells[column])
        if len(choices) > 1 and all(choices) and COLUMNS["A"][column] not in detail:
            gaps.append(Missing(substance, column, detail, choices))
    # If no detail settles it alone, the next question asks for the second one.
    settles = (gap for gap in gaps if all(len(values) == 1 for values in gap.choices.values()))
    return next(settles, gaps[0] if gaps else None)


def as_passages(question: str, rows: list[Substance], most: int = 12) -> list[Passage]:
    """The rows that fit the question, in words, so that the model reads values and never a grid.

    They come from each table and UN number in turn, so that a long entry does not crowd out the others.
    """
    entries: dict[tuple[str, str], list[Substance]] = {}
    for row in rows:
        entries.setdefault((row.table, row.un), []).append(row)
    found = []
    for entry in entries.values():
        fit = {id(row) for row in fitting(question, entry)}
        found.append([(row, n, len(entry)) for n, row in enumerate(entry, 1) if id(row) in fit])
    in_turn = [one for turn in zip_longest(*found) for one in turn if one]
    return [_in_words(row, place, of, -i) for i, (row, place, of) in enumerate(in_turn[:most], 1)]


def _in_words(row: Substance, place: int, of: int, number: int) -> Passage:
    cells = [f"{name}: {row.cells[c]}" for c, name in COLUMNS[row.table].items() if row.cells.get(c)]
    return Passage(
        number,
        {"A": "3.2.1 Tabelle A", "C": "3.2.3.2 Tabelle C"}[row.table],
        f"UN {row.un}" + (f", Zeile {place} von {of}" if of > 1 else ""),
        "",
        "Verzeichnis der gefährlichen Güter",
        f"{row.name}. {'; '.join(cells).rstrip('.')}.",
        row.page,
    )

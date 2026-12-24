"""When does the assistant ask back? The table decides, so every case can be checked."""

import pytest
from conftest import ROWS

from openbook import details


def of(un: str) -> list:
    return [row for row in ROWS if row.un == un]


def test_asks_for_the_packing_group_when_it_decides():
    gap = details.missing("Welche begrenzte Menge gilt für UN 9001?", of("9001"))
    assert (gap.detail, gap.values) == ("Verpackungsgruppe", {"II": "1 L", "III": "5 L"})


def test_asks_for_the_name_when_there_is_no_packing_group():
    gap = details.missing("Welche begrenzte Menge gilt für UN 9002?", of("9002"))
    assert (gap.detail, gap.values) == ("Benennung", {"PRÜFGAS, rein": "0", "PRÜFGAS, verdünnt": "120 ml"})


@pytest.mark.parametrize(
    "question",
    [
        "Welche begrenzte Menge gilt für UN 9001, Verpackungsgruppe III?",  # already said
        "Zu welcher Klasse gehört UN 9001?",  # the rows agree
        "Wie wird UN 9001 gestaut?",  # not a question about the table
    ],
)
def test_does_not_ask_when_nothing_depends_on_it(question):
    assert details.missing(question, of("9001")) is None


WORDS = {
    "3a": "Welche Klasse hat",
    "3b": "Welchen Klassifizierungscode hat",
    "5": "Welche Gefahrzettel braucht",
    "6": "Welche Sondervorschriften gelten für",
    "7a": "Welche begrenzte Menge gilt für",
    "7b": "Welche freigestellte Menge gilt für",
    "9": "Welche Ausrüstung braucht man für",
    "10": "Welche Lüftung ist nötig für",
    "12": "Wie viele Kegel führt man bei",
}


def test_every_substance_and_every_column(substances):
    """All of table A: it asks in exactly the cases where the rows of one UN number disagree."""
    by_un: dict[str, list] = {}
    for found in substances[0]:
        if found.table == "A":
            by_un.setdefault(found.un, []).append(found)
    asked = disagree = 0
    for un, rows in by_un.items():
        for column, words in WORDS.items():
            gap = details.missing(f"{words} UN {un}?", rows)
            differs = len({r.cells[column] for r in rows}) > 1
            assert bool(gap) is differs, (un, column)
            asked, disagree = asked + bool(gap), disagree + differs
    assert (len(by_un), asked) == (2354, 926)

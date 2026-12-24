"""When does the assistant ask back? The table decides, so every case can be checked."""

import pytest
from conftest import ROWS, row

from openbook import details


def of(un: str) -> list:
    return [row for row in ROWS if row.un == un]


def test_asks_for_the_packing_group_when_it_decides():
    gap = details.missing("Welche begrenzte Menge gilt für UN 9001?", of("9001"))
    assert gap.detail == "die Verpackungsgruppe"
    assert gap.choices == {"Verpackungsgruppe II": ["1 L"], "Verpackungsgruppe III": ["5 L"]}


def test_asks_for_the_name_when_there_is_no_packing_group():
    gap = details.missing("Welche begrenzte Menge gilt für UN 9002?", of("9002"))
    assert gap.detail == "die Benennung"
    assert gap.choices == {"PRÜFGAS, rein": ["0"], "PRÜFGAS, verdünnt": ["120 ml"]}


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


def settle(question: str, rows: list, asked: frozenset = frozenset()) -> None:
    """Takes every choice in turn and asks again, until nothing is missing."""
    gap = details.missing(question, rows)
    if not gap:
        return
    assert gap.detail not in asked, question
    for choice, values in gap.choices.items():
        again = f"{question} {choice}"
        assert {row.cells[gap.column] for row in details.fitting(again, rows)} == set(values), again
        settle(again, rows, asked | {gap.detail})


def test_every_substance_and_every_column(substances):
    """All of table A: it asks in exactly the cases where the rows of one UN number disagree, and
    whatever a person answers, it does not ask for the same thing twice."""
    by_un: dict[str, list] = {}
    for found in substances[0]:
        if found.table == "A":
            by_un.setdefault(found.un, []).append(found)
    asked, silent = 0, []
    for un, rows in by_un.items():
        for column, words in WORDS.items():
            question = f"{words} UN {un}?"
            gap = details.missing(question, rows)
            disagree = len({r.cells[column] for r in rows}) > 1
            if disagree and not gap:
                silent.append((un, column))
            assert disagree or not gap, question
            asked += bool(gap)
            settle(question, rows)
    assert (len(by_un), asked) == (2354, 925)
    # Nine gas cartridges with the same name and nine codes: only the code tells them apart.
    assert silent == [("2037", "3b")]


def test_a_long_entry_does_not_crowd_out_the_others():
    long = [row("9010", f"LANG {n}", "I", str(n)) for n in range(20)]
    found = details.as_passages("UN 9010 und UN 9003", [*long, *of("9003")])
    assert [passage.entry for passage in found[:3]] == [
        "UN 9010, Zeile 1 von 20",
        "UN 9003",
        "UN 9010, Zeile 2 von 20",
    ]
    assert len(found) == 12


@pytest.mark.parametrize("group", ["VG III", "Verpackungsgruppe: III", "VG 3", "pg iii"])
def test_only_rows_that_fit_the_question_are_shown(group):
    [found] = details.as_passages(f"UN 9001, {group}", of("9001"))
    assert found.entry == "UN 9001, Zeile 2 von 2" and "5 L" in found.body


@pytest.mark.parametrize(
    ("question", "groups"),
    [
        ("UN 9001, VG II oder III", {"II", "III"}),
        ("Verpackungsgruppen I bis III", {"I", "II", "III"}),
        ("VG I – II Fässer", {"I", "II"}),
        ("VG 2/3", {"II", "III"}),
        ("VG III, 1 oder mehr Fässer", {"III"}),  # one group, and an amount
        ("VG 3, 1.000 Liter oder 2 Fässer", {"III"}),
    ],
)
def test_the_packing_groups_in_a_question(question, groups):
    assert details.packing_groups(question) == groups


def test_a_table_row_is_one_sentence_with_one_full_stop():
    [found] = details.as_passages("UN 9004", [row("9004", "NAME", "II", "1 L", **{"13": "Nur lose."})])
    assert (
        found.body == "NAME. Klasse: 3; Verpackungsgruppe: II; Begrenzte Mengen: 1 L; Bemerkungen: Nur lose."
    )


def test_two_packing_groups_leave_the_question_open():
    assert details.missing("Welche begrenzte Menge gilt für UN 9001, VG II oder III?", of("9001"))


@pytest.mark.parametrize(
    ("question", "numbers"),
    [
        ("Wie viele Kegel braucht UN 9001 und 9002?", {"9001", "9002"}),
        ("UN9001/9003, un-nr. 9002", {"9001", "9002", "9003"}),
        ("Sind UN 9001 Testöl und für UN 9003 Kegel nötig?", {"9001", "9003"}),
        ("Gilt das für UN 9001 und für 9002 Kegel?", {"9001", "9002"}),
        ("UN 9001 und 9002 kg Sand im Jahr 9003", {"9001"}),
        ("UN 9001, 9002 Liter oder 9003 Fässer", {"9001"}),
        ("UN 9001 in 9002 IBC und UN 9003 und 9002 leere Kanister", {"9001", "9003"}),
        ("UN 9001 und 9002 Gasflaschen oder 9003 Stahlfässern", {"9001"}),
    ],
)
def test_every_un_number_in_a_question_is_found(db, question, numbers):
    assert {row.un for row in details.substances(db, "Test", question)} == numbers


def test_a_question_in_capitals_is_read_too():
    assert details.column_asked("WIE VIELE KEGEL BRAUCHT UN 9001?") == "12"


def test_the_name_of_a_substance_does_not_say_what_is_asked():
    asked = "Zu welcher Klasse gehört UN 3481, LITHIUM-IONEN-BATTERIEN IN AUSRÜSTUNGEN?"
    assert details.column_asked(asked) == "3a"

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


ACID = [
    row("9011", "PRÜFSÄURE", "I", "0"),
    row("9012", "PRÜFSÄURE, verdünnt", "II", "1 L"),
    row("9012", "PRÜFSÄURE, verdünnt", "III", "5 L"),
]


def test_asks_for_the_number_when_a_name_has_several():
    gap = details.missing("Welche begrenzte Menge gilt für Prüfsäure?", ACID)
    assert gap.question.startswith("PRÜFSÄURE hat mehrere Einträge") and gap.detail == "die UN-Nummer"
    assert gap.choices == {"UN 9011 PRÜFSÄURE": ["0"], "UN 9012 PRÜFSÄURE, verdünnt": ["1 L", "5 L"]}


def test_a_name_copied_from_the_table_leaves_only_its_own_rows():
    fog = [row(un, "NEBEL, giftig", "I", un) for un in ("9013", "9014")]
    gap = details.missing(
        "Welche begrenzte Menge gilt für Nebel, giftig?", [row("9013", "NEBEL", "I", "0"), *fog]
    )
    assert gap.choices == {"UN 9013 NEBEL, giftig": ["9013"], "UN 9014 NEBEL, giftig": ["9014"]}


@pytest.mark.parametrize("both", ["UN 9011 und UN 9012", "Prüfsäure und Testöl"])
def test_two_substances_are_no_reason_to_ask(both):
    assert details.missing(f"Welche begrenzte Menge gilt für {both}?", [*ACID, *of("9001")]) is None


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


def values(question: str, column: str, rows: list) -> set[str]:
    rows = [row for row in rows if row.table == "A"]
    return {row.cells[column] for row in details.fitting(question, rows)}


@pytest.fixture(scope="module")
def look_up(substances):
    """The rows for a question, found the way the assistant finds them, only without a database."""
    by_un: dict[str, list] = {}
    for found in substances[0]:
        by_un.setdefault(found.un, []).append(found)
    printed = {(found.un, found.name) for found in substances[0]}

    def rows(question: str) -> list:
        uns = details.numbers(question) or set().union(*details.called(question, printed).values())
        return [found for un in dict.fromkeys(uns) for found in by_un[un]]

    return rows


def settle(question: str, column: str, look_up, asked: frozenset = frozenset()) -> None:
    """Takes every choice in turn and asks again, until the table has one value for the question."""
    rows = look_up(question)
    gap = details.missing(question, rows)
    if not gap:
        assert len(values(question, column, rows)) == 1, question
        return
    assert gap.detail not in asked, question
    for choice, expected in gap.choices.items():
        again = f"{question} {choice}"  # as the page does it
        assert values(again, column, look_up(again)) == set(expected), again
        settle(again, column, look_up, asked | {gap.detail})


def play(name: str, look_up) -> tuple[int, list[str]]:
    """Every column for one substance: it asks in exactly the cases where the rows disagree, and whatever
    a person answers, it does not ask for the same thing twice. Counts the questions back, and names the
    columns where the rows disagree and it stays silent."""
    asked, silent = 0, []
    rows = look_up(f"Welche Klasse hat {name}?")
    for column, words in WORDS.items():
        question = f"{words} {name}?"
        gap = details.missing(question, rows)
        disagree = len({row.cells[column] for row in rows if row.table == "A"}) > 1
        assert disagree or not gap, question
        if gap:
            asked += 1
            settle(question, column, look_up)
        elif disagree:
            silent.append(column)
    return asked, silent


def test_every_substance_and_every_column(substances, look_up):
    numbers = {row.un for row in substances[0] if row.table == "A"}
    played = {un: play(f"UN {un}", look_up) for un in numbers}
    assert (len(played), sum(asked for asked, _ in played.values())) == (2354, 925)
    # Nine gas cartridges with the same name and nine codes: only the code tells them apart.
    assert {un: silent for un, (_, silent) in played.items() if silent} == {"2037": ["3b"]}


def test_every_name_and_every_column(substances, look_up):
    """The same for people who say "Schwefelsäure" and not "UN 1830"."""
    numbers: dict[str, set[str]] = {}
    for found in substances[0]:
        for name in details.names(found.name):
            numbers.setdefault(name, set()).add(found.un)
    general = {name for name, uns in numbers.items() if len(uns) > 12}
    assert general == {"geschosse", "munition", "patronen für waffen", "radioaktive stoffe", "raketen"}
    for name, uns in numbers.items():
        rows = look_up(f"Welche Klasse hat {name}?")
        assert {row.un for row in rows} == (set() if name in general else uns), name
    played = {name: play(name, look_up) for name in numbers.keys() - general}
    assert (len(played), sum(asked for asked, _ in played.values())) == (1661, 1427)
    silent = {name: silent for name, (_, silent) in played.items() if silent}
    assert silent == {"gaspatronen": ["3b"]}  # UN 2037 again


def test_a_long_entry_does_not_crowd_out_the_others():
    long = [row("9010", f"LANG {n}", "I", str(n)) for n in range(20)]
    found = details.as_passages("UN 9010 und UN 9003", [*long, *of("9003")])
    assert [passage.entry for passage in found[:3]] == [
        "UN 9010, Zeile 1 von 20",
        "UN 9003",
        "UN 9010, Zeile 2 von 20",
    ]
    assert len(found) == 12


@pytest.mark.parametrize(
    ("printed", "names"),
    [
        ("ETHANOL (ETHYLALKOHOL) oder ETHANOL, LÖSUNG (ETHYLALKOHOL, LÖSUNG)", {"ethanol", "ethylalkohol"}),
        ("SCHWEFELSÄURE mit mehr als 51 % Säure", {"schwefelsäure"}),
        ("1,2-DICHLORETHYLEN", {"1,2-dichlorethylen"}),
        ("DI-n-BUTYLAMIN", {"di-n-butylamin"}),
        ("EISEN(III)CHLORID, WASSERFREI", {"eisen(iii)chlorid"}),
        ("PHOSPHOR, WEISS oder GELB, UNTER WASSER oder IN LÖSUNG", {"phosphor"}),
        ("NITROCELLULOSE MIT mindestens 25 Masse-% WASSER", {"nitrocellulose"}),
        ("FARBE (einschließlich Farbe und Lack) oder FARBZUBEHÖRSTOFFE", {"farbzubehörstoffe"}),
        ("KOHLENWASSERSTOFFE, FLÜSSIG, N.A.G.", set()),
    ],
)
def test_the_names_people_use_for_a_printed_name(printed, names):
    assert details.names(printed) == names


PRINTED = [
    ("1035", "ETHAN"),
    ("1170", "ETHANOL (ETHYLALKOHOL)"),
    ("1830", "SCHWEFELSÄURE mit mehr als 51 % Säure"),
    ("1831", "SCHWEFELSÄURE, RAUCHEND"),
    ("1361", "KOHLE oder RUSS, tierischen oder pflanzlichen Ursprungs"),
]


@pytest.mark.parametrize(
    ("said", "numbers"),
    [
        ("Ethanol", {"1170"}),
        ("Ethan und Ethanol", {"1035", "1170"}),
        ("Schwefelsäure", {"1830", "1831"}),
        ("Schwefelsäure, rauchend", {"1831"}),
        ("des Ethylalkohols", {"1170"}),
        ("Ruß", {"1361"}),  # capitals have no ß
        ("Ethanolgemische", set()),
    ],
)
def test_the_longest_name_counts(said, numbers):
    assert set().union(*details.called(said, PRINTED).values()) == numbers


@pytest.mark.parametrize(
    ("question", "numbers"),
    [
        ("Welche begrenzte Menge gilt für Testöl?", {"9001"}),
        ("Welche Verpackungsgruppe hat das Prüfgas?", {"9002"}),
        ("Welche Klasse haben Testöl und Prüfgas?", {"9001", "9002"}),
        ("Welche Klasse hat UN 9003, anders als Testöl?", {"9003"}),  # a number counts more than a name
        ("Welche Klasse hat Testölfarbe?", set()),
        ("Wie wird Testöl gestaut?", set()),  # not a question about the table
    ],
)
def test_a_substance_is_found_by_its_name(db, question, numbers):
    assert {row.un for row in details.substances(db, "Test", question)} == numbers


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


def test_the_name_of_a_substance_does_not_say_what_is_asked(substances):
    """Batteries in equipment do not ask for the equipment."""
    printed = {row.name for row in substances[0]}
    looks_like_a_question = {name for name in printed if details.column_asked(name)}
    looks_like_a_question |= {n for name in printed for n in details.names(name) if details.column_asked(n)}
    assert not looks_like_a_question

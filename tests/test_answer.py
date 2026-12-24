"""The model may claim anything. What counts is checked here."""

from dataclasses import replace

import httpx
import pytest

from openbook import answer, check
from openbook.model import Model, ModelError, Usage
from openbook.search import Passage

SMOKING = Passage(
    1, "7.1.2", "", "Rauchen", "Betrieb", "Das Rauchen an Bord ist verboten, außer im Steuerhaus.", 11
)
GOOD = {
    "reason": "Rauchen ist nur im Steuerhaus erlaubt.",
    "rules": [{"passage": 1, "quote": "Rauchen an Bord ist verboten, außer im Steuerhaus"}],
    "settled": True,
    "choice": "B",
}


def changed(passage: int = 1, quote: str = "Rauchen an Bord ist verboten") -> dict:
    return GOOD | {"rules": [{"passage": passage, "quote": quote}]}


@pytest.mark.parametrize(
    ("quote", "real"),
    [
        ("Das Rauchen an Bord ist verboten", True),
        ("das  Rauchen an Bord\nist verboten,außer", True),  # case and spaces do not matter
        ("„... Rauchen an Bord ist verboten, …“\n", True),  # nor does what stands around the quote
        ("Das Rauchen ... außer im Steuerhaus", False),  # the part left out may turn the meaning around
        ("Das Rauchen an Bord ist erlaubt", False),
        ("auchen an Bord ist verboten", False),  # begins inside a word
        ("Das Rauchen an Bord ist verb", False),  # ends inside one
        ("verboten", False),  # too short to prove anything
        ("", False),
    ],
)
def test_a_quote_is_word_for_word(quote, real):
    assert bool(check.find(quote, SMOKING.body)) is real


@pytest.mark.parametrize(
    ("text", "cut"),
    [
        ("Rauchen, Feuer und/oder Licht sind verboten.", ["Rauchen, Feuer und", "oder Licht sind verboten"]),
        (
            "Ab einer Masse von 1,5 t gilt Absatz 7.1.4.1.",
            ["Ab einer Masse von 1", "5 t gilt Absatz 7.1.4.1"],
        ),
        ("Es gilt der Absatz 7.1.4.1.", ["Es gilt der Absatz 7.1.4"]),
        ("Für mehr als 23 000 kg gilt das nicht.", ["Für mehr als 23", "000 kg gilt das nicht"]),
        ("Bei -10 °C oder kälter ist es verboten.", ["10 °C oder kälter ist es verboten"]),
        ("Höchstens 10^3 Pa sind erlaubt.", ["Höchstens nur 10", "3 Pa sind erlaubt"]),
        ("Nicht-elektrische Maschinen sind erlaubt.", ["elektrische Maschinen sind erlaubt"]),
        ("Erlaubt sind Tankschiffe-Neubauten.", ["Erlaubt sind Tankschiffe"]),
    ],
)
def test_a_quote_is_not_cut_out_of_a_number_or_a_compound(text, cut):
    assert check.find(text, text)
    assert not any(check.find(quote, text) for quote in cut)


def test_two_numbers_side_by_side_are_not_one():
    lines = ["Stoffe der Klasse 6.1 3000", "100 Liter der Klasse 8 2 kg je Verpackung"]
    for quote in [*lines, "Stoffe der Klasse 6.1", "100 Liter der Klasse 8", "2 kg je Verpackung"]:
        assert check.find(quote, "\n".join(lines)) == quote


def test_a_quote_may_use_other_dashes_and_raised_digits():
    text = "Für nicht-entzündbare Gase gelten 0,45 m3 (450 Liter) – siehe unten."
    assert check.find("nicht‑entzündbare Gase gelten 0,45 m³ (450 Liter) - siehe unten", text)


@pytest.mark.parametrize(
    ("said", "invented"),
    [
        ("Nach 7.1.2 ist das verboten, siehe auch 7.1.", []),
        ("Die Grenze liegt bei 3.000 kg oder 1.5 Stunden, seit dem 1.1.2025.", []),
        ("Das steht in 7.1.9 und in Abschnitt 8.2.", ["7.1.9", "8.2"]),
    ],
)
def test_a_paragraph_number_must_be_one_that_was_shown(said, invented):
    shown = "[1] 7.1.2 (Betrieb > Rauchen)\nDas Rauchen ist verboten. Danach 1,5 Stunden lüften."
    assert [complaint.split()[0] for complaint in check.numbers(said, shown)] == invented


def test_the_quote_that_is_shown_comes_from_the_rules(model):
    typed = changed(quote="DAS RAUCHEN an Bord  ist verboten")
    result = answer.with_proof(model(typed), "Darf man rauchen?", [SMOKING], Usage(), exam=True)
    assert [proof.quote for proof in result.proofs] == ["Das Rauchen an Bord ist verboten"]


@pytest.mark.parametrize(
    ("said", "seen"),
    [
        ("Passage 2 Absatz 1 verbietet es.", "Passage 7.1.2 Absatz 1 verbietet es."),
        ("Das zeigen die Passagen [3], 1 und 2.", "Das zeigen die Passagen 7.1.3, 7.1.1 und 7.1.2."),
        ("Passage 1 und [3] Absatz 2", "Passage 7.1.1 und 7.1.3 Absatz 2"),
        ("Die Passagen 1 – 3 reichen.", "Die Passagen 7.1.1, 7.1.2, 7.1.3 reichen."),
        ("Passage 7.1.2 gilt, Passage 12 nicht.", "Passage 7.1.2 gilt, Passage 12 nicht."),
        ("Nach Passage 1 und 2.500 kg", "Nach Passage 7.1.1 und 2.500 kg"),
        ("Nach Passage 1 und 2 Stunden", "Nach Passage 7.1.1 und 2 Stunden"),
        ("Nach Passage 1, 3 Jahre", "Nach Passage 7.1.1, 3 Jahre"),
        ("Nach Passage 1, 3 und 12,5 m Abstand", "Nach Passage 7.1.1, 7.1.3 und 12,5 m Abstand"),
        ("Passage 0 gibt es nicht.", "Passage 0 gibt es nicht."),
    ],
)
def test_the_reader_sees_paragraphs_and_not_passage_numbers(model, said, seen):
    passages = [replace(SMOKING, number=number) for number in ("7.1.1", "7.1.2", "7.1.3")]
    result = answer.with_proof(model(GOOD | {"reason": said}), "Rauchen?", passages, Usage(), exam=True)
    assert result.fields["reason"] == seen


@pytest.mark.parametrize(
    ("quote", "real"),
    [
        ("TESTÖL. Klasse: 3; ... Begrenzte Mengen: 5 L; ...", True),
        ("Klasse: 3; … Begrenzte Mengen: 5 L", True),
        ("TESTÖL. Klasse: 3; ... Begrenzte Mengen: 1 L", False),  # one cell is wrong
        ("TESTÖL. ... Begrenzte Mengen: 5 Liter", False),
        ("TESTÖL. ... Verpackungsgruppe: ... 5 L", False),  # the value of another cell
        ("Verpackungsgruppe: ... Begrenzte Mengen: 5 L", False),  # half a cell is left out
        ("Klasse: 3; ...", False),  # too short to prove anything
        ("....................", False),
    ],
)
def test_cells_may_be_left_out_and_the_whole_row_is_shown(model, quote, real):
    body = "TESTÖL. Klasse: 3; Verpackungsgruppe: III; Gefahrzettel: 3; Begrenzte Mengen: 5 L."
    row = replace(SMOKING, id=-1, number="3.2.1 Tabelle A", entry="UN 9001", body=body)
    said = changed(quote=quote)
    result = answer.with_proof(model(said, said), "Menge?", [row], Usage(), exam=True)
    assert result.proven is real
    assert [proof.quote for proof in result.proofs] == [body if real else quote]


def test_a_correct_answer_needs_one_call(model):
    prepared, usage = model(GOOD), Usage()
    result = answer.with_proof(prepared, "Darf man rauchen?", [SMOKING], usage, exam=True)
    assert (result.proven, result.fields["choice"], usage.calls) == (True, "B", 1)
    assert [(proof.rule, proof.page) for proof in result.proofs] == [("7.1.2", 11)]


@pytest.mark.parametrize(
    ("wrong", "complaint"),
    [
        (changed(quote="Das Rauchen an Bord ist erlaubt"), "word for word"),
        (changed(passage=2), "no passage 2"),
        (changed(passage=2.0), "no passage 2"),
        (GOOD | {"reason": "Das steht in 7.1.9."}, "7.1.9 is not in the passages"),
    ],
)
def test_a_wrong_source_is_sent_back_once(model, wrong, complaint):
    prepared = model(wrong, GOOD)
    result = answer.with_proof(prepared, "Darf man rauchen?", [SMOKING], Usage(), exam=True)
    assert result.proven
    assert complaint in prepared.asked[1]["messages"][-1]["content"]


@pytest.mark.parametrize(
    "wrong",
    [
        changed(passage=0),
        changed(quote="Das Rauchen an Bord ist erlaubt"),
        GOOD | {"reason": "Das steht in 7.1.9."},
    ],
)
def test_a_source_that_stays_wrong_is_no_proof(model, wrong):
    result = answer.with_proof(model(wrong, wrong), "Darf man rauchen?", [SMOKING], Usage(), exam=True)
    assert not result.proven


@pytest.mark.parametrize("fields", [{"settled": False, "rules": []}, {"rules": []}, {"settled": False}])
def test_no_proof_without_a_settled_answer_and_a_rule(model, fields):
    result = answer.with_proof(model(GOOD | fields), "Darf man rauchen?", [SMOKING], Usage(), exam=True)
    assert not result.proven


def test_waits_and_tries_again_when_the_service_is_busy(model):
    usage = Usage()
    assert model(429, 503, GOOD).ask([], answer.CHOICE_WITH_PROOF, usage) == GOOD
    assert usage.calls == 1


def test_a_broken_answer_is_asked_for_once_more(model):
    usage = Usage()
    assert model("Sorry!", GOOD).ask([], answer.CHOICE_WITH_PROOF, usage) == GOOD
    assert usage.dollars == pytest.approx(0.002)  # both calls are paid for
    with pytest.raises(ModelError, match="agreed fields"):
        model("Sorry!", GOOD | {"choice": "E"}).ask([], answer.CHOICE_WITH_PROOF, usage)


def test_an_address_without_a_model_behind_it_is_named():
    page = httpx.MockTransport(lambda _: httpx.Response(200, text="<html>Welcome</html>"))
    wrong = Model("test/model", url="http://localhost:1/v1", http=httpx.Client(transport=page))
    with pytest.raises(ModelError, match="localhost:1/v1 does not answer like a language model"):
        wrong.ask([], answer.CHOICE_ONLY, Usage())


def test_errors_do_not_contain_the_key(model):
    prepared = model(401)
    with pytest.raises(ModelError) as error:
        prepared.ask([], answer.CHOICE_ONLY, Usage())
    assert "secret" not in str(error.value) + repr(prepared)

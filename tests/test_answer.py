"""The model may claim anything. What counts is checked here."""

import pytest

from openbook import answer, check
from openbook.model import ModelError, Usage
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
        ("das  Rauchen an Bord\nist verboten", True),  # case and line breaks do not matter
        ("Das Rauchen ... außer im Steuerhaus", True),  # a part may be skipped
        ("außer im Steuerhaus ... Das Rauchen", False),  # but not in the wrong order
        ("Das Rauchen an Bord ist erlaubt", False),
        ("verboten", False),  # too short to prove anything
        ("", False),
    ],
)
def test_a_quote_is_word_for_word(quote, real):
    assert check.is_quote(quote, SMOKING.body) is real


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
    ],
)
def test_a_wrong_source_is_sent_back_once(model, wrong, complaint):
    prepared = model(wrong, GOOD)
    result = answer.with_proof(prepared, "Darf man rauchen?", [SMOKING], Usage(), exam=True)
    assert result.proven
    assert complaint in prepared.asked[1]["messages"][-1]["content"]


@pytest.mark.parametrize("wrong", [changed(passage=0), changed(quote="Das Rauchen an Bord ist erlaubt")])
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


def test_errors_do_not_contain_the_key(model):
    prepared = model(401)
    with pytest.raises(ModelError) as error:
        prepared.ask([], answer.CHOICE_ONLY, Usage())
    assert "secret" not in str(error.value) + repr(prepared)

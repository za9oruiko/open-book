"""The search model as it runs on this machine."""

import pytest

from openbook import sources
from openbook.embed import Embedder

SMOKING, CARGO = "Das Rauchen an Bord ist verboten.", "Fässer müssen an Deck gestaut werden. " * 40


@pytest.fixture(scope="module")
def embedder():
    if not (sources.MODEL.path.exists() and sources.TOKENIZER.path.exists()):
        pytest.skip("the search model is missing, run: python -m openbook load")
    return Embedder()


def test_a_question_is_closest_to_its_answer(embedder):
    question = embedder.queries(["Darf man auf dem Schiff rauchen?"])[0]
    smoking, cargo = embedder.passages([SMOKING, CARGO])
    assert question @ smoking > question @ cargo


def test_a_vector_does_not_depend_on_the_other_texts(embedder):
    """In a batch it would, because the quantized model rounds all texts of a batch together."""
    alone, among_others = embedder.passages([SMOKING])[0], embedder.passages([CARGO, SMOKING])[1]
    assert (alone == among_others).all()

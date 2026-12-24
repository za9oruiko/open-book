"""The comparison of two ways to cut the rules, on a few invented ones."""

from collections import Counter
from dataclasses import replace

import pytest
from conftest import RULES, Words

from openbook import measure

QUESTION = "Darf man an Bord rauchen?"


def test_blind_pieces_hold_all_of_every_rule():
    rules = [replace(rule, text=rule.text * times) for rule, times in zip(RULES, (1, 40, 3, 25), strict=True)]
    pieces, holds = measure.cut(rules)
    assert {len(piece.text) for piece in pieces[:-1]} == {measure.PIECE}
    held = Counter()
    for shares in holds:
        held.update(shares)
    assert all(held[i] > 0.999 for i in range(len(rules)))


@pytest.mark.parametrize(
    ("share", "room", "found"), [(1.0, 10_000, True), (0.4, 10_000, False), (1.0, 1, False)]
)
def test_a_rule_is_found_with_half_of_its_text_in_the_room(loaded, db, monkeypatch, share, room, found):
    """Lüftung (7.1.3) never comes first for this question, so it needs room behind another passage."""
    monkeypatch.setattr(measure, "ROOM", room)
    ids = dict(db.execute("select number, id from passage where edition = 'Test'").fetchall())
    target = measure.Target(QUESTION, Words().queries([QUESTION])[0], frozenset([ids["7.1.3"]]))
    results = measure.hits(db, "Test", [target], lambda i: {i: share})
    assert results["by meaning"] == [found]

"""The search runs in SQL. BM25 is checked against a second implementation in plain Python."""

from collections import Counter
from math import log

import pytest
from conftest import Words

from openbook import search, store
from openbook.rules import Rule

QUESTION = "Ist das Rauchen im Laderaum verboten?"


def words(db, text: str) -> Counter:
    query = """select lexeme, cardinality(positions)
               from unnest(to_tsvector('german', %s)) as w (lexeme, positions)"""
    return Counter(dict(db.execute(query, [text]).fetchall()))


def add_newer(db) -> None:
    """A second edition that says something else about the same paragraph."""
    newer = [Rule("7.1.2", "", "Rauchen", "Betrieb", "Das Rauchen an Bord ist überall verboten.", 9)]
    store.add(db, "Newer", newer, [], store.embed(newer, Words()))


@pytest.mark.parametrize("editions", [1, 2])
def test_bm25_matches_the_textbook_formula(db, editions):
    if editions == 2:
        add_newer(db)
    rows = db.execute(
        "select id, concat_ws(' ', title, path, entry, body) from passage where edition = 'Test'"
    ).fetchall()
    bags = {i: words(db, text) for i, text in rows}
    mean = sum(bag.total() for bag in bags.values()) / len(bags)
    expected = {}
    for i, bag in bags.items():
        for word in words(db, QUESTION):
            holding = sum(word in other for other in bags.values())
            if word in bag:
                rarity = log(1 + (len(bags) - holding + 0.5) / (holding + 0.5))
                weight = bag[word] * 2.2 / (bag[word] + 1.2 * (0.25 + 0.75 * bag.total() / mean))
                expected[i] = expected.get(i, 0) + rarity * weight
    found = db.execute(search.BY_WORDS, {"question": QUESTION, "edition": "Test", "pool": 50}).fetchall()
    assert dict(found) == pytest.approx(expected)
    assert [i for i, _ in found] == sorted(expected, key=expected.get, reverse=True)


def both(db, edition: str) -> tuple[list[int], list[int]]:
    vector = Words().queries([QUESTION])[0]
    return search.by_words(db, edition, QUESTION), search.by_meaning(db, edition, vector)


def test_the_right_paragraph_comes_first(db):
    words, meaning = both(db, "Test")
    for ids in (words, meaning, search.fused(words, meaning)):
        assert search.fetch(db, ids[:1])[0].number == "7.1.2"


def test_a_passage_that_both_searches_find_wins():
    assert search.fused([1, 2, 3], [4, 2, 5])[0] == 2


def test_a_search_stays_in_its_edition(db):
    add_newer(db)
    for ids in both(db, "Test"):
        assert all("überall" not in passage.body for passage in search.fetch(db, ids))
    assert [len(ids) for ids in both(db, "Newer")] == [1, 1]


def test_loading_an_edition_again_replaces_only_this_one(db):
    count = "select edition, count(*) from passage group by edition order by edition"
    add_newer(db)
    add_newer(db)
    assert db.execute(count).fetchall() == [("Newer", 1), ("Test", 4)]


def test_named_rules_and_table_rows_come_before_the_search(loaded):
    """The best match by words would be 7.1.1. The question itself names 7.1.3."""
    passages = loaded.look_up("Gilt 7.1.3 auch für UN 9001?")
    assert [p.number for p in passages[:3]] == ["3.2.1 Tabelle A", "3.2.1 Tabelle A", "7.1.3"]
    assert "Begrenzte Mengen: 1 L" in passages[0].body
    assert len({p.id for p in passages}) == len(passages)

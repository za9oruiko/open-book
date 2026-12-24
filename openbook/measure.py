"""How often does the search find the paragraph that the exam authors name as the source?

Only questions whose sources are all narrow count: at most 12 passages each. "Part 9" would be easy to hit.
A paragraph is found when the model would get at least half of its text.
"""

from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy
import psycopg

from openbook import answer, search, store
from openbook.assistant import ENOUGH, Assistant
from openbook.exam import Question
from openbook.rules import Rule
from openbook.score import Share
from openbook.sit import as_text

NARROW = 12
TABLES = ("3.2.1", "3.2.3.2")
ROOM = 10_000  # characters, counted the way the model reads them
PIECE, OVERLAP = 1000, 200
PIECES = "every 1,000 characters"  # the name of the edition that holds them


@dataclass(frozen=True)
class Target:
    text: str
    vector: numpy.ndarray
    passages: frozenset[int]  # where the answer is


def targets(assistant: Assistant, questions: list[Question]) -> list[Target]:
    with assistant.db.connection() as db:
        numbers = db.execute(
            "select id, number from passage where edition = %s", [assistant.edition]
        ).fetchall()
    out = []
    for question in questions:
        groups = [
            {i for i, number in numbers if number == rule or number.startswith(rule + ".")}
            for rule in question.rules
            if rule not in TABLES
        ]
        if groups and "1.2.1" not in question.rules and all(0 < len(group) <= NARROW for group in groups):
            text = as_text(question)
            out.append(Target(text, assistant.embedder.queries([text])[0], frozenset().union(*groups)))
    return out


def hits(
    db: psycopg.Connection, edition: str, asked: list[Target], holds: Callable[[int], dict[int, float]]
) -> dict[str, list[bool]]:
    """For each question: is an official paragraph among the best results that fit into the room?

    `holds` says how much of which paragraph a passage has.
    """
    every = db.execute("select id from passage where edition = %s", [edition]).fetchall()
    sizes = {p.id: len(answer.show([p])) for p in search.fetch(db, [i for (i,) in every])}
    good: dict[str, list[bool]] = {"by words": [], "by meaning": [], "by both": []}
    for target in asked:
        words = search.by_words(db, edition, target.text)
        meaning = search.by_meaning(db, edition, target.vector)
        for how, ids in zip(good, (words, meaning, search.fused(words, meaning)), strict=True):
            used, seen = 0, Counter()
            for i in ids:
                used += sizes[i]
                if used > ROOM and seen:
                    break
                seen.update(holds(i))
            good[how].append(any(seen[passage] >= 0.5 for passage in target.passages))
    return good


def cut(rules: list[Rule]) -> tuple[list[Rule], list[dict[int, float]]]:
    """The usual alternative: pieces of 1,000 characters that overlap by 200, whatever is in them.

    Returns the pieces and, for each piece, how much of which rule it holds. Text that two pieces share
    counts twice, in their favour.
    """
    text, spans = "", []
    for rule in rules:
        start = len(text)
        text += f"{rule.number} {rule.title}\n{rule.text}\n"
        spans.append((start, len(text)))
    pieces, holds = [], []
    for start in range(0, len(text) - OVERLAP, PIECE - OVERLAP):
        end = start + PIECE
        pieces.append(Rule("", "", "", "", text[start:end], 0))
        shares = {i: (min(b, end) - max(a, start)) / (b - a) for i, (a, b) in enumerate(spans)}
        holds.append({i: share for i, share in shares.items() if share > 0})
    return pieces, holds


def compare(
    assistant: Assistant, questions: list[Question], rules: list[Rule]
) -> Iterator[tuple[str, Share]]:
    """Every way of cutting gets the same room for text. The last two lines compare what the model is given
    with a search alone, 16 passages each."""
    asked = targets(assistant, questions)
    pieces, holds = cut(rules)
    vectors = store.embed(pieces, assistant.embedder)
    with assistant.db.connection() as db:
        by_rule = hits(db, assistant.edition, asked, lambda i: {i: 1.0})
        yield from _shares("cut by rule", by_rule)
        first = _first(db, assistant.edition)
        store.add(db, PIECES, pieces, [], vectors)
        start = _first(db, PIECES)
        blind = hits(db, PIECES, asked, lambda i: {first + n: share for n, share in holds[i - start].items()})
        yield from _shares(PIECES, blind)
        db.rollback()
    pairs = Counter(zip(by_rule["by both"], blind["by both"], strict=True))
    yield "found by both only when cut by rule", Share(pairs[True, False], len(asked))
    yield f"found by both only when cut {PIECES}", Share(pairs[False, True], len(asked))
    ways = {"the search alone": _search_alone, "the whole look-up": _whole_look_up}
    for name, way in ways.items():
        good = sum(bool(way(assistant, target) & target.passages) for target in asked)
        yield f"{ENOUGH} paragraphs, {name}", Share(good, len(asked))


def _shares(name: str, found: dict[str, list[bool]]) -> Iterator[tuple[str, Share]]:
    for how, good in found.items():
        yield f"{name}, {how}", Share(sum(good), len(good))


def _search_alone(assistant: Assistant, target: Target) -> set[int]:
    with assistant.db.connection() as db:
        words = search.by_words(db, assistant.edition, target.text)
        meaning = search.by_meaning(db, assistant.edition, target.vector)
    return set(search.fused(words, meaning)[:ENOUGH])


def _whole_look_up(assistant: Assistant, target: Target) -> set[int]:
    question, options = target.text.split("\n", 1)
    return {passage.id for passage in assistant.look_up(question, options)}


def _first(db: psycopg.Connection, edition: str) -> int:
    return db.execute("select min(id) from passage where edition = %s", [edition]).fetchone()[0]

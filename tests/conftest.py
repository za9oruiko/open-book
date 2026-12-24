"""Shared pieces: a private PostgreSQL, a few invented rules, and the official files if they are there."""

import json
import os

import httpx
import numpy
import pytest

from openbook import exam, rules, sources, store, tables
from openbook.assistant import Assistant
from openbook.model import Model
from openbook.rules import Rule
from openbook.tables import Substance

# Fonts differ in width. WCAG 1.4.12 asks a page to bear this much space between letters.
WIDE_TEXT = "document.body.style.letterSpacing = '0.12em'"

# Lists short words and numbers that are cut in two. Only a word that is longer than the line may be.
CUT_WORDS = """() => {
  const cut = [], texts = document.createTreeWalker(document.querySelector("main"), NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    for (const { 0: word, index } of texts.currentNode.data.matchAll(/\\S+/g)) {
      const range = document.createRange();
      range.setStart(texts.currentNode, index);
      range.setEnd(texts.currentNode, index + word.length);
      if (/^[^-/]{2,16}$/.test(word) && range.getClientRects().length > 1) cut.push(word);
    }
  }
  return cut;
}"""

# Invented, so that no test depends on the real rules.
RULES = [
    Rule(
        "7.1.1", "", "Ladung", "Betrieb", "Fässer müssen an Deck gestaut werden. Ausnahmen gibt es nicht.", 10
    ),
    Rule("7.1.2", "", "Rauchen", "Betrieb", "Das Rauchen an Bord ist verboten, außer im Steuerhaus.", 11),
    Rule(
        "7.1.3",
        "",
        "Lüftung",
        "Betrieb",
        "Laderäume müssen vor dem Betreten eine Stunde gelüftet werden.",
        12,
    ),
    Rule("1.2.1", "Laderaum", "Begriffe", "", "Laderaum: ein Raum für Ladung.", 3),
]


def row(un: str, name: str, group: str, quantity: str, **cells: str) -> Substance:
    empty = dict.fromkeys(tables.COLUMNS["A"], "")
    return Substance("A", un, name, 400, empty | {"3a": "3", "4": group, "7a": quantity} | cells)


ROWS = [
    row("9001", "TESTÖL", "II", "1 L"),
    row("9001", "TESTÖL", "III", "5 L"),
    row("9002", "PRÜFGAS, rein", "", "0"),
    row("9002", "PRÜFGAS, verdünnt", "", "120 ml"),
    row("9003", "MUSTERSTOFF", "I", "0"),
]


class Words:
    """Stands in for the search model: texts that share words point in a similar direction."""

    def queries(self, texts: list[str]) -> numpy.ndarray:
        out = numpy.zeros((len(texts), 384), dtype=numpy.float32)
        for vector, text in zip(out, texts, strict=True):
            for word in text.casefold().split():
                vector[sum(word.encode()) % 384] += 1
            vector /= numpy.linalg.norm(vector) or 1
        return out

    passages = queries


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    """TEST_DATABASE_URL if it is set, otherwise a private PostgreSQL that lives as long as the tests."""
    if url := os.environ.get("TEST_DATABASE_URL"):
        yield url
        return
    import pixeltable_pgserver

    with pixeltable_pgserver.get_server(tmp_path_factory.mktemp("pg")) as running:
        yield running.get_uri()


@pytest.fixture(scope="session")
def loaded(server):
    words = Words()
    with store.connect(server) as pool:
        with pool.connection() as db:
            store.prepare(db)
            store.add(db, "Test", RULES, ROWS, store.embed(RULES, words))
        yield Assistant(pool, words, "Test")


@pytest.fixture
def db(loaded):
    """A connection whose changes are taken back after the test."""
    with loaded.db.connection() as connection:
        yield connection
        connection.rollback()


@pytest.fixture
def model():
    """A model that gives the prepared answers in turn and keeps what it was asked."""

    def prepare(*answers: dict | int | str, cost: float = 0.001) -> Model:
        left, asked = list(answers), []

        def reply(request: httpx.Request) -> httpx.Response:
            asked.append(json.loads(request.content))
            answer = left.pop(0)
            if isinstance(answer, int):
                return httpx.Response(answer)
            text = answer if isinstance(answer, str) else json.dumps(answer)
            usage = {"prompt_tokens": 100, "completion_tokens": 10, "cost": cost}
            return httpx.Response(200, json={"choices": [{"message": {"content": text}}], "usage": usage})

        prepared = Model(
            "test/model", key="sk-secret", http=httpx.Client(transport=httpx.MockTransport(reply))
        )
        prepared.pause = 0
        prepared.asked = asked
        return prepared

    return prepare


@pytest.fixture(scope="session")
def browser():
    from playwright.sync_api import Error, sync_playwright

    with sync_playwright() as playwright:
        try:
            running = playwright.chromium.launch()
        except Error:
            pytest.skip("no browser, run: playwright install chromium")
        yield running
        running.close()


def _official(source: sources.Source):
    if not source.path.exists():
        pytest.skip(f"{source.file} is missing, run: python -m openbook load")
    return source.path


@pytest.fixture(scope="session")
def questions():
    return exam.parse(_official(sources.EXAM))


@pytest.fixture(scope="session")
def substances():
    return tables.read(_official(sources.RULES))


@pytest.fixture(scope="session")
def regulations(substances):
    return rules.parse(sources.RULES.path, substances[1])

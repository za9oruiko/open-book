"""The page in a real browser, against the real API and a prepared model."""

import socket
import threading
import time

import pytest
import uvicorn
from conftest import CUT_WORDS, WIDE_TEXT
from test_api import ANSWER

from openbook import api
from openbook.answer import Proof
from openbook.assistant import Reply


@pytest.fixture
def page(browser, loaded, model, monkeypatch):
    """Opens the page with the given answers of the model behind it."""
    stops = []

    def opened(*answers, **options):
        monkeypatch.setattr(api, "start", lambda: (loaded, model(*answers) if answers else None))
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(api.app, port=port, log_level="error"))
        thread = threading.Thread(target=server.run)
        thread.start()
        while not server.started:
            time.sleep(0.02)
        view = browser.new_page(**options)
        problems = []
        view.on("pageerror", lambda error: problems.append(str(error)))
        view.on("console", lambda said: problems.append(said.text) if said.type == "error" else None)
        view.goto(f"http://127.0.0.1:{port}/")
        stops.append((server, thread, view))
        view.problems = problems
        return view

    yield opened
    for server, thread, view in stops:
        view.close()
        server.should_exit = True
        thread.join()


def ask(view, question: str) -> str:
    view.get_by_label("Question").fill(question)
    view.get_by_role("button", name="Ask", exact=True).click()
    view.locator("#answer h2").wait_for()
    return view.locator("#answer").inner_text()


def test_an_answer_shows_its_proof(page):
    view = page(ANSWER)
    text = ask(view, "Darf man an Bord rauchen?")
    assert ANSWER["answer"] in text and "7.1.2" in text
    assert "Das Rauchen an Bord ist verboten" in view.locator("blockquote").inner_text()
    assert "table row" not in text
    assert view.get_by_role("link", name="page 11").get_attribute("href").endswith("#page=11")
    assert view.problems == []


def test_a_missing_detail_is_one_click_away(page):
    quote = {"passage": 1, "quote": "Begrenzte Mengen: 5 L"}
    view = page(ANSWER | {"reason": "Siehe Tabelle A.", "rules": [quote], "answer": "5 Liter."})
    text = ask(view, "Welche begrenzte Menge gilt für Testöl?")
    assert "One detail is missing" in text and "1 L" in text
    view.get_by_role("button", name="Verpackungsgruppe III 5 L").click()
    view.get_by_text("5 Liter.").wait_for()
    text = view.locator("#answer").inner_text()
    assert "UN 9001, Zeile 2 von 2" in text and "table row, written out as text" in text
    assert view.get_by_label("Question").input_value().endswith("Testöl? Verpackungsgruppe III")


def test_text_from_the_model_is_never_run_as_code(page):
    view = page(ANSWER | {"answer": "<img src=x onerror=alert(1)>"})
    assert "<img src=x" in ask(view, "Darf man an Bord rauchen?")
    assert view.locator("#answer img").count() == 0


def test_a_failure_is_shown_and_the_page_stays_usable(page):
    view = page(401, ANSWER)
    view.get_by_label("Question").fill("Darf man an Bord rauchen?")
    view.get_by_role("button", name="Ask", exact=True).click()
    view.get_by_text("No answer").wait_for()
    assert ANSWER["answer"] in ask(view, "Darf man an Bord rauchen?")


@pytest.mark.parametrize("width", [320, 1280])
def test_nothing_sticks_out_of_the_screen(page, loaded, monkeypatch, width):
    name = "ETHYLENGLYCOLMONOMETHYLETHERACETAT"  # one word, from table A
    reply = Reply("needs_detail", name, name, [Proof(name, 1, name)], {name: name})
    monkeypatch.setattr(loaded, "ask", lambda *_: reply)
    view = page(viewport={"width": width, "height": 800})
    ask(view, "Welche begrenzte Menge gilt?")
    view.evaluate(WIDE_TEXT)
    assert view.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert view.evaluate(CUT_WORDS) == []

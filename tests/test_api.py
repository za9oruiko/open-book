"""The page and the request behind it, with a prepared model instead of a real one."""

import json

import pytest
from fastapi.testclient import TestClient

from openbook import api

ANSWER = {
    "reason": "Das Rauchen ist nur im Steuerhaus erlaubt.",
    "rules": [{"passage": 1, "quote": "Das Rauchen an Bord ist verboten, außer im Steuerhaus."}],
    "settled": True,
    "answer": "Nein, nur im Steuerhaus.",
}


@pytest.fixture
def client(loaded, model, monkeypatch):
    def start(*answers):
        prepared = model(*answers)
        monkeypatch.setattr(api, "start", lambda: (loaded, prepared))
        return TestClient(api.app), prepared

    return start


def test_an_answer_comes_with_paragraph_quote_and_page(client):
    web, _ = client(ANSWER)
    with web:
        reply = web.post("/ask", json={"question": "Darf man an Bord rauchen?"}).json()
    assert (reply["status"], reply["text"]) == ("answered", ANSWER["answer"])
    assert reply["rules"][0]["rule"] == "7.1.2"
    assert reply["rules"][0]["link"].endswith("ADN_2025de.pdf#page=11")


def test_a_missing_detail_is_asked_for_without_any_model_call(client):
    web, prepared = client()
    with web:
        reply = web.post("/ask", json={"question": "Welche begrenzte Menge gilt für UN 9001?"}).json()
    assert (reply["status"], reply["choices"]) == (
        "needs_detail",
        {"Verpackungsgruppe II": "1 L", "Verpackungsgruppe III": "5 L"},
    )
    assert prepared.asked == []


def test_nothing_of_an_unproven_answer_is_shown(client):
    quote = "Rauchen ist überall erlaubt, immer."
    invented = {"reason": quote, "rules": [{"passage": 1, "quote": quote}], "settled": True, "answer": quote}
    web, _ = client(invented, invented)
    with web:
        reply = web.post("/ask", json={"question": "Darf man an Bord rauchen?"})
    assert "überall erlaubt" not in reply.text
    assert reply.json()["status"] == "no_proof"
    assert reply.json()["rules"][0]["rule"] == "7.1.2"  # the closest paragraphs, for a person to read


def test_without_a_key_the_search_still_works(loaded, monkeypatch):
    monkeypatch.setattr(api, "start", lambda: (loaded, None))
    with TestClient(api.app) as web:
        reply = web.post("/ask", json={"question": "Darf man an Bord rauchen?"}).json()
        assert web.get("/health").json() == {"edition": "Test", "passages": 4, "model": None}
    assert reply["status"] == "no_model"
    assert reply["rules"][0]["rule"] == "7.1.2"


def test_a_failing_model_gives_a_clear_error_without_the_key(client):
    web, _ = client(401)
    with web:
        reply = web.post("/ask", json={"question": "Darf man an Bord rauchen?"})
    assert reply.status_code == 502
    assert "HTTP 401" in reply.text and "secret" not in reply.text


@pytest.mark.parametrize("question", ["", "UN", "x" * 2001, " \n " * 5, None])
def test_questions_have_a_sensible_length(client, question):
    web, _ = client()
    with web:
        assert web.post("/ask", json={"question": question}).status_code == 422


def test_odd_characters_do_no_harm(client):
    web, prepared = client(ANSWER)
    body = json.dumps({"question": "Darf man\0 an \ud800 Bord\nrauchen?"})
    with web:
        sent = web.post("/ask", content=body, headers={"content-type": "application/json"})
        assert sent.status_code == 200, sent.text
    assert prepared.asked[0]["messages"][1]["content"].endswith("Question: Darf man an Bord rauchen?")


def test_the_page_runs_only_its_own_code(client):
    web, _ = client()
    with web:
        page = web.get("/")
        assert page.status_code == 200
        assert page.headers["Content-Security-Policy"].startswith("default-src 'self'")
        for file in ("style.css", "app.js", "parts.js"):
            assert web.get(f"/static/{file}").status_code == 200

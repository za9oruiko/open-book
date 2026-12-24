"""Sitting the exam: the log, the spending limit and what gets published."""

import json

import pytest

from openbook import sit
from openbook.exam import Question
from openbook.model import ModelError

ANSWER = {"reason": "Weil.", "choice": "A"}
PROVEN = {
    "reason": "Weil.",
    "rules": [{"passage": 1, "quote": "Das Rauchen an Bord ist verboten"}],
    "settled": True,
    "choice": "A",
}


def question(number: int, source: str = "7.1.2", part: int = 110, topic: int = 1) -> Question:
    options = dict(zip("ABCD", ["Ja", "Nein", "Manchmal", "Nie"], strict=True))
    text = "Ist das Rauchen an Bord verboten?"
    return Question(f"{part} {topic:02}.0-{number:02}", text, options, "A", source, 1)


THREE = [question(1), question(2), question(3)]


def test_an_interrupted_exam_continues_where_it_stopped(loaded, model, tmp_path):
    log = tmp_path / "log.jsonl"
    sit.sit(loaded, model(ANSWER), THREE[:1], "memory", log, workers=1, limit=1)
    second = model(ANSWER, ANSWER)
    rows = sit.sit(loaded, second, THREE, "memory", log, workers=2, limit=1)
    assert [row["id"] for row in sorted(rows, key=lambda row: row["id"])] == [q.id for q in THREE]
    assert len(second.asked) == 2


def test_no_question_starts_once_the_money_is_spent(loaded, model, tmp_path):
    prepared = model(ANSWER, ANSWER, ANSWER, cost=0.3)
    rows = sit.sit(loaded, prepared, THREE, "memory", tmp_path / "log.jsonl", workers=1, limit=0.5)
    assert len(rows) == len(prepared.asked) == 2


def test_a_model_that_ignores_the_format_gets_no_point_and_the_exam_goes_on(loaded, model, tmp_path):
    prepared = model("Sorry!", "Sorry!", ANSWER)
    rows = sit.sit(loaded, prepared, THREE[:2], "memory", tmp_path / "log.jsonl", workers=1, limit=1)
    assert [row["choice"] for row in rows] == ["", "A"]


def test_a_refused_key_stops_the_exam(loaded, model, tmp_path):
    with pytest.raises(ModelError, match="HTTP 401"):
        sit.sit(loaded, model(401), THREE, "memory", tmp_path / "log.jsonl", workers=1, limit=1)


def test_answers_that_are_paid_for_are_kept_when_another_one_fails(loaded, model, tmp_path):
    log = tmp_path / "log.jsonl"
    with pytest.raises(ModelError):
        sit.sit(loaded, model(ANSWER, 401, ANSWER), THREE, "memory", log, workers=3, limit=1)
    assert len(sit.read_log(log)) == 2


def test_the_three_ways_differ_only_in_what_the_model_sees(loaded, model, tmp_path):
    asked = {}
    for way in sit.WAYS:
        prepared = model(ANSWER if way == "memory" else PROVEN)
        [row] = sit.sit(loaded, prepared, THREE[:1], way, tmp_path / f"{way}.jsonl", workers=1, limit=1)
        assert row["choice"] == "A"
        assert row["proven"] is (way != "memory")
        asked[way] = prepared.asked[0]["messages"][1]["content"]
    assert [rule in asked["memory"] for rule in ("7.1.2", "7.1.3")] == [False, False]
    assert [rule in asked["search"] for rule in ("7.1.2", "7.1.3")] == [True, True]
    assert [rule in asked["given"] for rule in ("7.1.2", "7.1.3")] == [True, False]


def test_the_published_result_holds_no_text(loaded, model, tmp_path):
    rows = sit.sit(loaded, model(PROVEN), THREE[:1], "search", tmp_path / "log.jsonl", workers=1, limit=1)
    sit.publish(rows, tmp_path / "result.csv")
    text = (tmp_path / "result.csv").read_text()
    assert "7.1.2" in text
    assert "Rauchen" not in text and "Weil" not in text
    assert "Rauchen" in json.dumps(rows, ensure_ascii=False)  # the private log keeps it

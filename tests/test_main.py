"""The commands: what they print, and what they say when something is missing."""

import json
import sys

import psycopg
import pytest
from conftest import ROWS, RULES, Words
from psycopg.conninfo import make_conninfo
from test_score import POOL, answered

from openbook import __main__ as program
from openbook import assistant, exam, rules, score, sit, sources, store, tables
from openbook.model import Model


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in ("DATABASE_URL", "MODEL", "MODEL_URL", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    def command(*words: str) -> None:
        monkeypatch.setattr(sys, "argv", ["openbook", *words])
        program.main()

    return command


def test_a_question_without_a_model_shows_the_closest_paragraphs(run, loaded, monkeypatch, capsys):
    monkeypatch.setattr(assistant, "start", lambda: loaded)
    run("ask", "Darf man an Bord rauchen?")
    text = capsys.readouterr().out
    assert "No language model is set up" in text
    assert text.index("[7.1.2] page 11") < text.index("[7.1.3] page 12")


def test_a_missing_detail_is_listed_with_its_values(run, loaded, monkeypatch, capsys):
    monkeypatch.setattr(assistant, "start", lambda: loaded)
    run("ask", "Welche begrenzte Menge gilt für UN 9001?")
    assert "Verpackungsgruppe II: 1 L\n  Verpackungsgruppe III: 5 L" in capsys.readouterr().out


@pytest.fixture
def empty(server) -> str:
    """The address of a database without any table."""
    with psycopg.connect(server, autocommit=True) as db:
        db.execute("drop database if exists empty")
        db.execute("create database empty")
    return make_conninfo(server, dbname="empty")


def test_rules_are_loaded_once_and_again_when_the_code_that_reads_them_changes(
    run, empty, monkeypatch, capsys
):
    monkeypatch.setenv("DATABASE_URL", empty)
    monkeypatch.setattr(sources, "ALL", ())
    monkeypatch.setattr(tables, "read", lambda _: (ROWS, set()))
    monkeypatch.setattr(rules, "parse", lambda *_: RULES)
    monkeypatch.setattr(program, "Embedder", Words)
    said = []
    for readers in (store.READERS, store.READERS, store.READERS[1:]):
        monkeypatch.setattr(store, "READERS", readers)
        run("load")
        said.append(capsys.readouterr().out.splitlines()[-1])
    assert said == ["Loaded.", "Already loaded.", "Loaded."]
    with psycopg.connect(empty) as db:
        assert store.size(db, sources.EDITION) == len(RULES)


def test_every_missing_step_is_named(run, empty, monkeypatch):
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        run("ask", "Darf man an Bord rauchen?")
    monkeypatch.setenv("DATABASE_URL", empty)
    with pytest.raises(SystemExit, match="openbook load"):
        run("ask", "Darf man an Bord rauchen?")
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody@127.0.0.1:1/none")
    with pytest.raises(SystemExit, match="refused"):
        run("ask", "Darf man an Bord rauchen?")


@pytest.mark.parametrize("words", [["score"], ["paper", "run", "model"], ["compare"]])
def test_without_the_official_files_it_says_how_to_get_them(run, monkeypatch, tmp_path, words):
    monkeypatch.setattr(sources, "DATA", tmp_path / "empty")
    with pytest.raises(SystemExit, match="openbook load"):
        run(*words)


def test_a_paper_that_is_not_complete_is_not_shown(run, monkeypatch):
    monkeypatch.setattr(program, "catalogue", lambda: POOL)
    with pytest.raises(SystemExit, match="not answered the whole"):
        run("paper", "m-search", "Model")


def test_a_trial_does_not_shorten_the_published_result(run, loaded, model, tmp_path, monkeypatch):
    monkeypatch.setattr(program, "catalogue", lambda: POOL)
    monkeypatch.setattr(assistant, "start", lambda: loaded)
    monkeypatch.setattr(Model, "from_env", lambda: model())
    log = tmp_path / "runs/model-memory.jsonl"
    log.parent.mkdir()
    row = {"tokens_in": 1, "tokens_out": 1, "rules": []}
    log.write_text("".join(json.dumps(answered(q) | row) + "\n" for q in POOL))
    run("exam", "memory", "--papers")
    assert len(score.read(tmp_path / "results/model-memory.csv")) == len(POOL)


def test_the_document_must_show_the_published_results(run, tmp_path, monkeypatch):
    monkeypatch.setattr(program, "catalogue", lambda: POOL)
    trial = [q for paper in exam.sample_papers(POOL).values() for q in paper]
    sit.publish(
        [answered(q) | {"tokens_in": 1, "tokens_out": 1, "rules": []} for q in trial],
        tmp_path / "results/m-search.csv",
    )
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/results.md").write_text("Nothing here yet.")
    with pytest.raises(SystemExit, match="differs"):
        run("score", "--check")
    runs = {"m-search": score.read(tmp_path / "results/m-search.csv")}
    (tmp_path / "docs/results.md").write_text(f"# Results\n\n{score.table(runs, POOL)}\n")
    run("score", "--check")

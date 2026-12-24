"""Sits the exam: every question once, in one of three ways, with a log that survives an interruption."""

import csv
import json
import time
from collections.abc import Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import asdict
from pathlib import Path
from threading import Lock

from openbook import answer, details, search
from openbook.assistant import Assistant
from openbook.exam import Question
from openbook.model import Model, NoAnswer, Usage
from openbook.search import Passage

WAYS = {
    "memory": "The model alone, no rules",
    "search": "With the passages this project finds",
    "given": "With the paragraph the catalogue names",
}
FIELDS = ["id", "right", "choice", "proven", "rules", "tokens_in", "tokens_out", "dollars", "seconds"]


def options(question: Question) -> str:
    return "\n".join(f"{letter}) {text}" for letter, text in question.options.items())


def as_text(question: Question) -> str:
    return f"{question.text}\n{options(question)}"


def official(assistant: Assistant, question: Question, most: int = 24) -> list[Passage]:
    """The passages under the rule numbers the catalogue gives, without the very broad ones."""
    found = []
    with assistant.db.connection() as db:
        if "Tabelle" in question.source:
            rows = details.substances(db, assistant.edition, question.text, options(question))
            found += details.as_passages(as_text(question), rows)
        for number in question.rules:
            ids = search.under(db, assistant.edition, [number], most + 1)
            if len(ids) <= most:
                found += search.fetch(db, ids)
    return found


def one(model: Model, question: Question, way: str, passages: list[Passage]) -> dict:
    """Asks one question. A model that cannot keep to the agreed fields gets no point for it."""
    usage, start = Usage(), time.monotonic()
    try:
        if way == "memory":
            result = answer.from_memory(model, as_text(question), usage)
        else:
            result = answer.with_proof(model, as_text(question), passages, usage, exam=True)
    except NoAnswer as error:
        result = answer.Result({"choice": "", "reason": str(error)}, [], False)
    return {
        "id": question.id,
        "right": question.right,
        "choice": result.fields["choice"],
        "proven": result.proven,
        "rules": [asdict(proof) for proof in result.proofs],
        "reason": result.fields["reason"],
        "tokens_in": usage.tokens_in,
        "tokens_out": usage.tokens_out,
        "dollars": round(usage.dollars, 6),
        "seconds": round(time.monotonic() - start, 1),
    }


def prepare(
    assistant: Assistant, questions: list[Question], way: str
) -> Iterator[tuple[Question, list[Passage]]]:
    for question in questions:
        if way == "memory":
            yield question, []
        elif way == "search":
            yield question, assistant.look_up(question.text, options(question))
        elif passages := official(assistant, question):
            yield question, passages


def sit(
    assistant: Assistant,
    model: Model,
    questions: list[Question],
    way: str,
    log: Path,
    workers: int,
    limit: float,
) -> list[dict]:
    """Answers what the log does not hold yet. No new question starts once `limit` dollars are spent.

    Each worker writes its answer down itself. If one question fails, the others that are already paid for
    are not lost.
    """
    done = {row["id"]: row for row in read_log(log)}
    spent = sum(row["dollars"] for row in done.values())
    todo = prepare(assistant, [q for q in questions if q.id not in done], way)
    log.parent.mkdir(parents=True, exist_ok=True)
    running: set[Future] = set()
    lock = Lock()

    def answered(question: Question, passages: list[Passage]) -> dict:
        row = one(model, question, way, passages)
        with lock:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
            file.flush()
        return row

    with log.open("a") as file, ThreadPoolExecutor(workers) as pool:
        while True:
            while len(running) < workers and spent < limit and (item := next(todo, None)):
                running.add(pool.submit(answered, *item))
            if not running:
                return [done[q.id] for q in questions if q.id in done]
            finished, running = wait(running, return_when=FIRST_COMPLETED)
            for row in (future.result() for future in finished):
                spent += row["dollars"]
                done[row["id"]] = row


def read_log(log: Path) -> list[dict]:
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def publish(rows: Iterable[dict], path: Path) -> None:
    """The result without a sentence from the rules: letters, the names of the rules, cost."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as file:
        out = csv.DictWriter(file, FIELDS, extrasaction="ignore", lineterminator="\n")
        out.writeheader()
        for row in sorted(rows, key=lambda row: row["id"]):
            named = " | ".join(rule["rule"] for rule in row["rules"])
            out.writerow({**row, "proven": int(row["proven"]), "rules": named})

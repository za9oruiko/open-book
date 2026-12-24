"""python -m openbook load | ask | exam | score | paper | compare | serve"""

import argparse
import os
import sys
from pathlib import Path

import psycopg

from openbook import assistant, demo, exam, measure, rules, score, sit, sources, store, tables
from openbook.embed import Embedder
from openbook.exam import Question
from openbook.model import Model, ModelError

NO_MODEL = "No language model is set up, see .env.example."
RUNS = Path("runs")  # full answers with quotes, stays on this machine
RESULTS = Path("results")  # letters and rule numbers, in the repository


def catalogue() -> list[Question]:
    if not sources.EXAM.path.exists():
        sys.exit("The question catalogue is not here yet. Run: python -m openbook load")
    return exam.parse(sources.EXAM.path)


def load(_: argparse.Namespace) -> None:
    """Downloads the official files and fills the database."""
    for source in sources.ALL:
        print(source.file, flush=True)
        sources.fetch(source)
    version = store.version()
    with store.connect() as pool, pool.connection() as db:
        store.prepare(db)
        if store.holds(db, sources.EDITION, version):
            print("Already loaded.")
            return
        substances, pages = tables.read(sources.RULES.path)
        passages = rules.parse(sources.RULES.path, pages)
        print(f"{len(passages)} passages, {len(substances)} table rows. Computing vectors.", flush=True)
        vectors = store.embed(passages, Embedder())
        store.add(db, sources.EDITION, passages, substances, vectors, sources.RULES.url, version)
    print("Loaded.")


def ask(given: argparse.Namespace) -> None:
    """Answers one question."""
    reply = assistant.start().ask(Model.from_env(), given.question)
    if reply.status == "no_model":
        print(f"{NO_MODEL} These are the closest paragraphs.")
    else:
        print(reply.text or "No answer with proof. These are the closest paragraphs.")
    for detail, value in reply.choices.items():
        print(f"  {detail}: {value}")
    if reply.reason:
        print(f"\n{reply.reason}")
    for proof in reply.rules:
        print(f"\n[{proof.rule}] page {proof.page}\n{proof.quote}")


def take(given: argparse.Namespace) -> None:
    """Sits the official exam."""
    model = Model.from_env() or sys.exit(NO_MODEL)
    questions = catalogue()
    name = f"{model.name.split('/')[-1]}-{given.way}"
    log = RUNS / f"{name}.jsonl"
    if given.papers:
        papers = exam.sample_papers(questions).values()
        questions = [q for q in questions if any(q in paper for paper in papers)]
    rows = sit.sit(assistant.start(), model, questions, given.way, log, given.workers, given.limit)
    sit.publish(sit.read_log(log), RESULTS / f"{name}.csv")
    print(f"{name}: {score.share(rows, score.is_right)}, ${sum(row['dollars'] for row in rows):.2f}")


def show(given: argparse.Namespace) -> None:
    """Prints what the published results are worth."""
    questions = catalogue()
    runs = {path.stem: score.read(path) for path in sorted(RESULTS.glob("*.csv"))}
    table = score.table(runs, questions)
    print(table)
    if given.check and table not in Path("docs/results.md").read_text():
        sys.exit("The table in docs/results.md differs from the published results.")


def paper(given: argparse.Namespace) -> None:
    """Writes one paper with its answers for the static demo."""
    rows = sit.read_log(RUNS / f"{given.run_name}.jsonl")
    demo.write(demo.paper(catalogue(), rows, given.model))


def compare(_: argparse.Namespace) -> None:
    """Measures the search on the paragraphs the exam authors name."""
    questions, ready = catalogue(), assistant.start()
    _, pages = tables.read(sources.RULES.path)
    for name, found in measure.compare(ready, questions, rules.parse(sources.RULES.path, pages)):
        print(f"{name}: {found}", flush=True)


def serve(_: argparse.Namespace) -> None:
    """Starts the web page and the API."""
    import uvicorn

    uvicorn.run("openbook.api:app", host=os.environ.get("HOST", "127.0.0.1"), port=8000)


def main() -> None:
    parser = argparse.ArgumentParser(prog="openbook")
    commands = parser.add_subparsers(required=True)
    every = {
        "load": load,
        "ask": ask,
        "exam": take,
        "score": show,
        "paper": paper,
        "compare": compare,
        "serve": serve,
    }
    for name, run in every.items():
        commands.add_parser(name, help=run.__doc__).set_defaults(run=run)
    commands.choices["ask"].add_argument("question")
    taking = commands.choices["exam"]
    taking.add_argument("way", choices=sit.WAYS, help="; ".join(f"{k}: {v}" for k, v in sit.WAYS.items()))
    taking.add_argument("--papers", action="store_true", help="only two papers of 30 questions, as a trial")
    taking.add_argument("--workers", type=int, default=8)
    taking.add_argument("--limit", type=float, default=0.5, help="start no question after this many dollars")
    commands.choices["score"].add_argument(
        "--check", action="store_true", help="compare with docs/results.md"
    )
    commands.choices["paper"].add_argument("run_name", help="for example claude-haiku-5.5-search")
    commands.choices["paper"].add_argument("model", help="how the page names the model")
    given = parser.parse_args()
    try:
        given.run(given)
    except (ModelError, psycopg.OperationalError) as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        sys.exit("Stopped.")


if __name__ == "__main__":
    main()

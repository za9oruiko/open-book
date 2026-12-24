"""What the published answers are worth. Works from the CSV files alone, without any model."""

import csv
import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from statistics import median

from openbook import exam, sit
from openbook.exam import Question


@dataclass(frozen=True)
class Share:
    hits: int
    of: int

    @property
    def value(self) -> float:
        return self.hits / self.of if self.of else 0.0

    @property
    def interval(self) -> tuple[float, float]:
        """95% Wilson interval."""
        if not self.of:
            return 0.0, 0.0
        z, n, p = 1.96, self.of, self.value
        middle = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return middle - half, middle + half

    @property
    def short(self) -> str:
        return f"{self.hits} of {self.of} ({self.value:.0%})" if self.of else ""

    def __str__(self) -> str:
        low, high = self.interval
        return f"{self.hits} of {self.of}, {self.value:.1%} ({low:.1%} to {high:.1%})"


def share(rows: Iterable[dict], test: Callable[[dict], bool]) -> Share:
    results = [test(row) for row in rows]
    return Share(sum(results), len(results))


def is_right(row: dict) -> bool:
    return row["choice"] == row["right"]


def names_the_source(named: list[str], question: Question) -> bool:
    """The answer cites the paragraph the catalogue names, or a part of it."""
    numbers = [name.split()[0] for name in named]
    return any(n == rule or n.startswith(rule + ".") for n in numbers for rule in question.rules)


def papers_passed(questions: list[Question], right: set[str], vessel: str, papers: int = 10_000) -> float:
    """How often the recorded answers pass a paper drawn by the official rule."""
    rng = random.Random(2025)  # noqa: S311
    passed = sum(
        sum(q.id in right for q in exam.paper(questions, vessel, rng)) >= exam.PASS_MARK
        for _ in range(papers)
    )
    return passed / papers


def read(path: Path) -> list[dict]:
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        row["proven"] = row["proven"] == "1"
        row["rules"] = [name for name in row["rules"].split(" | ") if name]
        row["dollars"], row["seconds"] = float(row["dollars"]), float(row["seconds"])
    return rows


def papers(questions: list[Question], rows: list[dict]) -> str:
    """Passed papers: of 10,000 drawn ones for each vessel, or of the sample papers that are complete."""
    right = {row["id"] for row in rows if is_right(row)}
    if len(rows) == len(questions):
        return " / ".join(f"{papers_passed(questions, right, vessel):.0%}" for vessel in exam.MATRIX)
    asked = {row["id"] for row in rows}
    drawn = [
        paper for paper in exam.sample_papers(questions).values() if asked.issuperset(q.id for q in paper)
    ]
    passed = sum(sum(q.id in right for q in paper) >= exam.PASS_MARK for paper in drawn)
    return f"{passed} of {len(drawn)}" if drawn else ""


def table(runs: dict[str, list[dict]], questions: list[Question]) -> str:
    """The results as they stand in docs/results.md: what the rules add, and what a proof is worth."""
    by_id = {q.id: q for q in questions}
    models = sorted({name.rsplit("-", 1)[0] for name in runs})
    first = ["| Right answers | From memory | With the search | With the official paragraph |"]
    second = [
        "| With the search | Papers passed | Answers with proof | Right among these |"
        " Proof is the official paragraph | Seconds | Cost |"
    ]
    first += ["| --- | ---: | ---: | ---: |"]
    second += ["| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for model in models:
        cells = [share(runs.get(f"{model}-{way}", []), is_right).short for way in sit.WAYS]
        first.append(f"| {model} | {' | '.join(cells)} |")
        rows = runs.get(f"{model}-search")
        if not rows:
            continue
        proven = [row for row in rows if row["proven"]]
        named = [row for row in proven if by_id[row["id"]].rules]
        cells = [
            papers(questions, rows),
            Share(len(proven), len(rows)).short,
            share(proven, is_right).short,
            share(named, lambda row: names_the_source(row["rules"], by_id[row["id"]])).short,
            f"{median(row['seconds'] for row in rows):.0f}",
            f"${sum(row['dollars'] for row in rows):.2f}",
        ]
        second.append(f"| {model} | {' | '.join(cells)} |")
    return "\n".join([*first, "", *second])

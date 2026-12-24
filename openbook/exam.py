"""The official question catalogue: 30 questions make a paper, 25 right answers pass it."""

import random
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from openbook import pdf

HEAD = re.compile(r"^(\d{3} \d{2}\.\d-\d{2})\s*(.*?)\s*\b([ABCD])$")
ID = re.compile(r"^\d{3} \d{2}\.\d-\d{2}\b")
WITHDRAWN = re.compile(r"gestrichen", re.I)
OPTION = re.compile(r"^([ABCD])\s+(.*)$")
FURNITURE = re.compile(
    r"^(Allgemein|Trockengüterschifffahrt|Tankschifffahrt"
    r"|Nummer Quelle.*|Richtige|Antwort|Prüfungsziel \d.*)$"
)
FOOTER = 50  # points from the lower edge, below them stands the page number
RULE = re.compile(r"(?<![\d.])\d(?:\.\d+)+(?![\d.]*\d)")
ELSEWHERE = re.compile(r"(?:Artikel|Frage) \d+\.\d+")  # CEVNI, or a question on the checklist

# How many questions each topic gives to a paper: (all vessels, this kind of vessel).
# Directive on the use of the catalogue, 31 January 2025, section 3.1.1.
MATRIX = {
    "dry cargo": {
        1: (1, 0),
        2: (2, 3),
        3: (0, 2),
        4: (2, 0),
        5: (2, 0),
        6: (2, 5),
        7: (2, 2),
        8: (2, 3),
        9: (2, 0),
    },
    "tank vessel": {
        1: (1, 0),
        2: (2, 2),
        3: (0, 3),
        4: (2, 1),
        5: (2, 0),
        6: (2, 4),
        7: (2, 2),
        8: (2, 3),
        9: (2, 0),
    },
}
PART = {"110": "general", "120": "dry cargo", "130": "tank vessel"}
PASS_MARK = 25


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    options: dict[str, str]
    right: str
    source: str  # as printed: "7.1.4.1, 7.2.4.1" or "Allgemeine Grundkenntnisse"
    page: int

    @property
    def part(self) -> str:
        return PART[self.id[:3]]

    @property
    def topic(self) -> int:
        return int(self.id[4:6])

    @property
    def rules(self) -> list[str]:
        """Rule numbers the catalogue names as the source of the answer."""
        return list(dict.fromkeys(RULE.findall(ELSEWHERE.sub("", self.source))))


def parse(path: Path) -> list[Question]:
    blocks: list[list[pdf.Line]] = []
    keep = False
    for line in pdf.read(path):
        if line.bottom < FOOTER or not re.search(r"\w", line.text):
            continue
        if ID.match(line.text):
            keep = not WITHDRAWN.search(line.text)
            if keep:
                blocks.append([])
        if keep and not (FURNITURE.match(line.text) and line.x < 170 or line.text in ("Richtige", "Antwort")):
            blocks[-1].append(line)
    mend = pdf.hyphens(path)
    return [_question(block, mend) for block in blocks]


def _question(block: list[pdf.Line], mend: Callable[[str], str]) -> Question:
    head = HEAD.match(block[0].text)
    if not head:
        raise ValueError(f"page {block[0].page}: cannot read the heading {block[0].text!r}")
    text: list[str] = []
    options: dict[str, list[str]] = {}
    for line in block[1:]:
        option = OPTION.match(line.text)
        if option and option[1] == "ABCD"[len(options) : len(options) + 1] and line.x < 195:
            options[option[1]] = [option[2]]
        elif options:
            options[max(options)].append(line.text)
        else:
            text.append(line.text)
    if list(options) != list("ABCD"):
        raise ValueError(f"{head[1]}: found the options {list(options)}")
    return Question(
        id=head[1],
        text=mend(pdf.flow(text)),
        options={letter: mend(pdf.flow(parts)) for letter, parts in options.items()},
        right=head[3],
        source=head[2].strip(),
        page=block[0].page,
    )


def paper(questions: list[Question], vessel: str, rng: random.Random) -> list[Question]:
    """One exam paper, drawn the way the directive prescribes."""
    drawn = []
    for topic, counts in MATRIX[vessel].items():
        for part, count in zip(("general", vessel), counts, strict=True):
            pool = [q for q in questions if q.part == part and q.topic == topic]
            drawn += rng.sample(pool, count)
    return drawn


def sample_papers(questions: list[Question]) -> dict[str, list[Question]]:
    """The same two papers every time, one for each kind of vessel."""
    rng = random.Random(2025)  # noqa: S311
    return {vessel: paper(questions, vessel, rng) for vessel in MATRIX}

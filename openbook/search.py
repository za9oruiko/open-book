"""Finds the paragraphs that answer a question: by words, by meaning, or both."""

import re
from dataclasses import dataclass

import numpy
import psycopg

# A rule number in running text: 7.1.4.1, but not the amount 3.000 and not the date 1.1.2025.
RULE = re.compile(r"(?<![\d.])\d\.\d{1,2}(?:\.\d{1,3})*(?![\d.]*\d)")
# What follows a number that is an amount and not a name.
OF = (
    r"\s*(?:[°%]|(?:k?g|t|m?l|[ckm]?m[²³23]?|bar|k?Pa)\b|Tonne|Liter|Kilo|Gramm|Meter|Grad"
    r"|Stunde|Minute|(?:Tag|Monat|Jahr)(?:en?)?\b|Wochen?\b|(?:leere|volle)[nr]?\b"
    r"|\w*(?i:stück(?:en?)?|fass|fässern?|kanistern?|kisten?|sack|säcken?|paletten?|flaschen?|containern?"
    r"|ibc|personen)\b)"
)

BY_WORDS = """
with query as (
    select distinct unnest(tsvector_to_array(to_tsvector('german', %(question)s))) as lexeme
), corpus as (
    select count(*) as n, avg(length)::float8 as mean from passage where edition = %(edition)s
), found as (
    select p.id, p.length, word.times, count(*) over (partition by lexeme) as holding
    from query join word using (lexeme) join passage p on p.id = word.passage
    where p.edition = %(edition)s
)
select id, sum(ln(1 + (n - holding + 0.5)::float8 / (holding + 0.5))
               * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * length / mean))) as score
from found cross join corpus
group by id order by score desc, id limit %(pool)s
"""

BY_MEANING = """
select id, 1 - (meaning <=> %(vector)s) as score
from passage where edition = %(edition)s
order by meaning <=> %(vector)s, id limit %(pool)s
"""


@dataclass(frozen=True)
class Passage:
    id: int
    number: str
    entry: str
    title: str
    path: str
    body: str
    page: int

    @property
    def label(self) -> str:
        return f"{self.number} {self.entry}".strip()

    @property
    def is_table_row(self) -> bool:
        """Written out by `details`. It has no place among the stored passages, so its id is negative."""
        return self.id < 0


def by_words(db: psycopg.Connection, edition: str, question: str, pool: int = 50) -> list[int]:
    rows = db.execute(BY_WORDS, {"question": question, "edition": edition, "pool": pool})
    return [row[0] for row in rows]


def by_meaning(db: psycopg.Connection, edition: str, vector: numpy.ndarray, pool: int = 50) -> list[int]:
    rows = db.execute(BY_MEANING, {"vector": vector, "edition": edition, "pool": pool})
    return [row[0] for row in rows]


def fused(*lists: list[int]) -> list[int]:
    """Reciprocal rank fusion: a passage that both lists like beats one that only one list loves."""
    score: dict[int, float] = {}
    for found in lists:
        for rank, passage in enumerate(found):
            score[passage] = score.get(passage, 0) + 1 / (60 + rank)
    return sorted(score, key=lambda passage: (-score[passage], passage))


def under(db: psycopg.Connection, edition: str, numbers: list[str], most: int) -> list[int]:
    """The first passages of each of these rules, 7.1.5 and everything below it."""
    query = """select id from passage where edition = %s and (number = %s or starts_with(number, %s))
               order by id limit %s"""
    return [
        row[0]
        for number in dict.fromkeys(numbers)
        for row in db.execute(query, [edition, number, number + ".", most])
    ]


def fetch(db: psycopg.Connection, ids: list[int]) -> list[Passage]:
    rows = db.execute(
        "select id, number, entry, title, path, body, page from passage where id = any(%s)", [ids]
    )
    by_id = {row[0]: Passage(*row) for row in rows}
    return [by_id[i] for i in ids]

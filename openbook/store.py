"""Loads the rules into PostgreSQL."""

import hashlib
import os
from importlib.resources import files

import numpy
import psycopg
from pgvector.psycopg import register_vector
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from openbook import sources
from openbook.embed import Embedder
from openbook.rules import Rule
from openbook.tables import Substance

READERS = ("pdf.py", "rules.py", "tables.py", "embed.py", "store.py")


def connect(url: str | None = None) -> ConnectionPool:
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Set DATABASE_URL to the address of a PostgreSQL with pgvector.")
    with psycopg.connect(url) as db:
        db.execute("create extension if not exists vector")
    return ConnectionPool(url, min_size=1, max_size=8, configure=register_vector, open=True)


def searchable(rule: Rule) -> str:
    """What the vector is made of. The titles say what a bare paragraph is about."""
    return "\n".join(filter(None, [f"{rule.number} {rule.title}".strip(), rule.path, rule.entry, rule.text]))


def prepare(db: psycopg.Connection) -> None:
    """Creates the tables on first use."""
    db.execute(files("openbook").joinpath("schema.sql").read_text())


def size(db: psycopg.Connection, edition: str) -> int:
    """How many passages of an edition are loaded. A new database has none and not even the table."""
    [table] = db.execute("select to_regclass('passage')").fetchone()
    if not table:
        return 0
    return db.execute("select count(*) from passage where edition = %s", [edition]).fetchone()[0]


def version() -> str:
    """Changes with the PDF, the search model and the code that reads them, so that old text never stays."""
    code = [files("openbook").joinpath(name).read_bytes() for name in READERS]
    both = f"{sources.RULES.sha256} {sources.MODEL.sha256}".encode()
    return hashlib.sha256(b"".join([*code, both])).hexdigest()


def holds(db: psycopg.Connection, edition: str, version: str) -> bool:
    return db.execute("select version from edition where id = %s", [edition]).fetchone() == (version,)


def add(
    db: psycopg.Connection,
    edition: str,
    rules: list[Rule],
    substances: list[Substance],
    vectors: numpy.ndarray,
    source: str = "",
    version: str = "",
) -> None:
    """One edition of the rules, in place of an older copy. Several editions can live side by side."""
    db.execute("delete from edition where id = %s", [edition])
    first = db.execute("select coalesce(max(id) + 1, 0) from passage").fetchone()[0]
    first_row = db.execute("select coalesce(max(id) + 1, 0) from substance").fetchone()[0]
    db.execute("insert into edition values (%s, %s, %s)", [edition, source, version])
    with db.cursor() as cursor:
        cursor.executemany(
            "insert into passage values (%s, %s, %s, %s, %s, %s, %s, %s, 0, %s)",
            [
                (first + i, edition, r.number, r.entry, r.title, r.path, r.text, r.page, vector)
                for i, (r, vector) in enumerate(zip(rules, vectors, strict=True))
            ],
        )
        cursor.executemany(
            "insert into substance values (%s, %s, %s, %s, %s, %s, %s)",
            [
                (first_row + i, edition, s.table, s.un, s.name, s.page, Jsonb(s.cells))
                for i, s in enumerate(substances)
            ],
        )
    db.execute(
        """insert into word
           select lexeme, p.id, cardinality(positions)
           from passage p,
                unnest(to_tsvector('german', concat_ws(' ', p.title, p.path, p.entry, p.body)))
                    as w (lexeme, positions, weights)
           where p.edition = %s""",
        [edition],
    )
    db.execute(
        """update passage set length = counted.n
           from (select passage, sum(times) as n from word group by passage) counted
           where counted.passage = passage.id and edition = %s""",
        [edition],
    )
    db.execute("analyze")


def embed(rules: list[Rule], embedder: Embedder) -> numpy.ndarray:
    return embedder.passages([searchable(rule) for rule in rules])

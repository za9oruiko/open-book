"""Collects what a person would look up for a question, and answers from it."""

from dataclasses import dataclass, field

from psycopg_pool import ConnectionPool

from openbook import answer, details, search, sources, store
from openbook.answer import Proof
from openbook.embed import Embedder
from openbook.model import Model, Usage
from openbook.search import Passage

ENOUGH = 16  # paragraphs handed to the model, on top of the table rows


@dataclass
class Reply:
    status: str  # "answered", "needs_detail", "no_proof" or "no_model"
    text: str = ""
    reason: str = ""
    rules: list[Proof] = field(default_factory=list)
    choices: dict[str, str] = field(default_factory=dict)
    usage: Usage = field(default_factory=Usage)


@dataclass
class Assistant:
    db: ConnectionPool
    embedder: Embedder
    edition: str

    def look_up(self, question: str, options: str = "") -> list[Passage]:
        """Table rows for the substances, rules that these and the question refer to, then the search."""
        text = f"{question}\n{options}".strip()
        vector = self.embedder.queries([text])[0]
        with self.db.connection() as db:
            rows = details.substances(db, self.edition, question, options)
            found = details.as_passages(text, rows)
            ids = search.under(db, self.edition, search.RULE.findall(text)[:8], 1)
            ids += search.under(db, self.edition, details.related(question, rows), 3)
            ids += search.fused(
                search.by_words(db, self.edition, text), search.by_meaning(db, self.edition, vector)
            )
            return found + search.fetch(db, list(dict.fromkeys(ids))[:ENOUGH])

    def ask(self, model: Model | None, question: str) -> Reply:
        with self.db.connection() as db:
            gap = details.missing(question, details.substances(db, self.edition, question))
        if gap:
            choices = {detail: " oder ".join(values) for detail, values in gap.choices.items()}
            return Reply("needs_detail", text=gap.question, choices=choices)
        passages = self.look_up(question)
        near = [Proof(p.label, p.page, p.body) for p in passages[:5]]
        if model is None:
            return Reply("no_model", rules=near)
        usage = Usage()
        result = answer.with_proof(model, question, passages, usage)
        if not result.proven:  # nothing the model wrote gets through, a person reads the paragraphs
            return Reply("no_proof", rules=near, usage=usage)
        fields = result.fields
        return Reply("answered", fields["answer"], fields["reason"], result.proofs, usage=usage)


def start() -> Assistant:
    """The assistant on the loaded rules, or a word on what is missing."""
    pool = store.connect()
    with pool.connection() as db:
        loaded = store.size(db, sources.EDITION)
    if not loaded:
        pool.close()
        raise SystemExit("The rules are not loaded yet. Run: python -m openbook load")
    return Assistant(pool, Embedder(), sources.EDITION)

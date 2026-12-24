"""From a question to an answer with proof, or to an honest "I cannot prove it"."""

import json
import re
from dataclasses import dataclass

from openbook import check
from openbook.model import Model, Usage
from openbook.search import OF, Passage

TASK = """You answer questions about the ADN, the rules for carrying dangerous goods on inland waterways.
Use only the passages from the rules that come with the question. Do not use what you remember.

Fields, in this order:
- "reason": two or three short sentences in the language of the question.
- "rules": the passages that prove the answer, one to three. "passage" is the number in square brackets.
  "quote" is the decisive part of that passage, copied word for word in one piece, at most 300 characters.
- "settled": true if the passages settle the question. If they do not, say false and leave "rules" empty.
"""

CHOOSE = '- "choice": the letter of the best option. Always choose one, even if nothing is settled.\n'
REPLY = '- "answer": the answer itself in one or two sentences, in the language of the question.\n'

FROM_MEMORY = """You sit the official exam about the ADN, the rules for carrying dangerous goods on inland
waterways. Answer from memory.

Fields, in this order:
- "reason": two or three short sentences in the language of the question.
- "choice": the letter of the best option.
"""

RULES = {
    "type": "array",
    "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["passage", "quote"],
        "properties": {"passage": {"type": "integer"}, "quote": {"type": "string"}},
    },
}


def _schema(**fields: dict) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(fields),
        "properties": fields,
    }


TEXT = {"type": "string"}
LETTER = {"type": "string", "enum": ["A", "B", "C", "D"]}
CHOICE_WITH_PROOF = _schema(reason=TEXT, rules=RULES, settled={"type": "boolean"}, choice=LETTER)
REPLY_WITH_PROOF = _schema(reason=TEXT, rules=RULES, settled={"type": "boolean"}, answer=TEXT)
CHOICE_ONLY = _schema(reason=TEXT, choice=LETTER)


@dataclass(frozen=True)
class Proof:
    rule: str
    page: int
    quote: str


@dataclass
class Result:
    fields: dict
    proofs: list[Proof]
    proven: bool  # settled, and every quote is really in the rule it names


def show(passages: list[Passage]) -> str:
    """Numbered, so that the model points at a passage and never writes a rule number itself."""
    return "\n\n".join(
        f"[{n}] {p.label} ({' > '.join(filter(None, [p.path, p.title]))})\n{p.body}"
        for n, p in enumerate(passages, 1)
    )


def named(text: str, passages: list[Passage]) -> str:
    """The model knows the passages by number, the reader by name: "Passage 2" becomes "Passage 7.1.2"."""

    def names(found: re.Match) -> str:
        first, last = (int(n) for n in (re.findall(r"\d+", found[0]) * 2)[:2])
        return ", ".join(p.label for p in passages[first - 1 : last]) or found[0]

    number = r"(?:\[\d+\]|\d+\b)(?![.,]\d)"
    one = rf"{number}(?:(?:\s?[–-]\s?| bis ){number}(?!{OF}))?"
    listed = rf"\b[Pp]assagen? {one}(?:(?:, | und | oder ){one}(?!{OF}))*"
    return re.sub(listed, lambda found: re.sub(one, names, found[0]), text)


def with_proof(
    model: Model, question: str, passages: list[Passage], usage: Usage, exam: bool = False
) -> Result:
    """Asks, checks every quote, and gives the model one chance to correct itself."""
    schema = CHOICE_WITH_PROOF if exam else REPLY_WITH_PROOF
    shown = f"{show(passages)}\n\nQuestion: {question}"
    messages = [
        {"role": "system", "content": TASK + (CHOOSE if exam else REPLY)},
        {"role": "user", "content": shown},
    ]
    for _ in range(2):
        fields = model.ask(messages, schema, usage)
        cited = [(int(rule["passage"]), rule["quote"]) for rule in fields["rules"]]
        said = f"{fields['reason']} {fields.get('answer', '')}"
        problems = check.quotes(cited, passages) + check.numbers(said, shown)
        if not problems:
            break
        messages += [
            {"role": "assistant", "content": json.dumps(fields, ensure_ascii=False)},
            {"role": "user", "content": "\n".join(problems) + "\nCorrect this and answer again in full."},
        ]
    proofs = [
        Proof(source.label, source.page, check.find(quote, source.body) or quote)
        for source, quote in ((passages[n - 1], quote) for n, quote in cited if 1 <= n <= len(passages))
    ]
    fields |= {field: named(fields[field], passages) for field in ("reason", "answer") if field in fields}
    return Result(fields, proofs, fields["settled"] and bool(proofs) and not problems)


def from_memory(model: Model, question: str, usage: Usage) -> Result:
    messages = [{"role": "system", "content": FROM_MEMORY}, {"role": "user", "content": question}]
    return Result(model.ask(messages, CHOICE_ONLY, usage), [], False)

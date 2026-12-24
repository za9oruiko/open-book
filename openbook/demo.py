"""Writes the answers of one exam paper into a file for the static demo in site/."""

import json
from pathlib import Path
from statistics import median

from openbook import exam, sources
from openbook.exam import Question

FILE = Path("site/paper.json")


def paper(questions: list[Question], rows: list[dict], model: str) -> dict:
    """The dry cargo paper of `exam.sample_papers` with everything the page shows."""
    by_id = {row["id"]: row for row in rows}
    drawn = sorted(exam.sample_papers(questions)["dry cargo"], key=lambda q: q.id)
    if not all(question.id in by_id for question in drawn):
        raise SystemExit("This run has not answered the whole dry cargo paper yet.")
    answers = []
    for question in drawn:
        row = by_id[question.id]
        proofs = row["rules"] if row["proven"] else []
        answers.append(
            {
                "text": question.text,
                "options": question.options,
                "right": question.right,
                "choice": row["choice"],
                "reason": row["reason"],
                "proven": row["proven"],
                "rules": [{**proof, "link": sources.link(proof["page"])} for proof in proofs],
            }
        )
    seconds = round(median(by_id[question.id]["seconds"] for question in drawn))
    return {"model": model, "pass": exam.PASS_MARK, "seconds": seconds, "answers": answers}


def write(data: dict) -> None:
    FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")

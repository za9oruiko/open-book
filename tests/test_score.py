"""The arithmetic behind the published numbers."""

import pytest
from test_sit import question

from openbook import exam, score
from openbook.exam import MATRIX, Question

POOL = [
    question(n, part=part, topic=t) for part in (110, 120, 130) for t in range(1, 10) for n in range(1, 11)
]


@pytest.mark.parametrize(
    ("hits", "of", "low", "high"),
    [(8, 10, 0.490, 0.943), (0, 10, 0.0, 0.278), (500, 691, 0.689, 0.756)],
)
def test_the_interval_is_wilsons(hits, of, low, high):
    assert score.Share(hits, of).interval == pytest.approx((low, high), abs=0.001)


@pytest.mark.parametrize("vessel", MATRIX)
def test_how_often_a_paper_is_passed(vessel):
    everything = {q.id for q in POOL}
    assert score.papers_passed(POOL, everything, vessel, 200) == 1
    assert score.papers_passed(POOL, set(), vessel, 200) == 0
    some = {q.id for q in POOL if not q.id.endswith(("-01", "-02"))}
    assert 0.2 < score.papers_passed(POOL, some, vessel, 2000) < 0.8  # 8 of 10 right, 25 of 30 needed


def answered(asked: Question, choice: str = "A", proof: str = "") -> dict:
    rules = [proof] if proof else []
    row = {"id": asked.id, "right": "A", "choice": choice, "proven": bool(proof), "rules": rules}
    return row | {"dollars": 0.001, "seconds": 12.0}


def test_the_table_counts_what_the_answers_say():
    """A trial of two papers: 6 wrong answers in the second one, one of them with a proof."""
    dry, tank = exam.sample_papers(POOL).values()
    wrong = {q.id for q in [q for q in tank if q not in dry][-6:]}
    trial = [q for q in POOL if q in dry or q in tank]
    proofs = dict(zip([q.id for q in trial], ["7.1.2.1", "9.9.9", "7.1.2"], strict=False))
    proofs[min(wrong)] = "7.1.2"
    found = [answered(q, "B" if q.id in wrong else "A", proofs.get(q.id, "")) for q in trial]
    alone = [answered(q, "B") for q in trial]
    lines = score.table({"small-search": found, "small-memory": alone}, POOL).splitlines()
    n = len(trial)
    assert lines[2] == f"| small | 0 of {n} (0%) | {n - 6} of {n} ({(n - 6) / n:.0%}) |  |"
    assert lines[-1] == (
        f"| small | 1 of 2 | 4 of {n} ({4 / n:.0%}) | 3 of 4 (75%) | 3 of 4 (75%) | 12 | ${n * 0.001:.2f} |"
    )


def test_a_run_that_was_cut_short_passes_and_fails_no_paper():
    assert score.papers(POOL, [answered(q, "B") for q in POOL[:40]]) == ""


def test_the_table_also_works_before_the_search_was_tried():
    first, _, *models = score.table({"small-memory": [answered(q) for q in POOL]}, POOL).splitlines()
    assert "From memory" in first
    assert models[0] == f"| small | {len(POOL)} of {len(POOL)} (100%) |  |  |"


@pytest.mark.parametrize(
    ("named", "official"),
    [(["7.1.2"], True), (["7.1.2.1"], True), (["7.1"], False), (["7.1.20"], False), ([], False)],
)
def test_the_named_paragraph_is_the_official_one_or_inside_it(named, official):
    assert score.names_the_source(named, question(1)) is official

"""Does a run pass? It may find the clauses of one question fewer than the Baseline."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from evals.gate import Verdict
from evals.policy_search.questions import SETTLEMENT

if TYPE_CHECKING:
    from pathlib import Path

    from evals.policy_search.score import SearchScore

# Named after the suite: the folder will hold another suite's Baseline too.
BASELINE = SETTLEMENT / "policy-search-baseline.json"

_QUESTIONS_BELOW = 1


class SearchBaseline(BaseModel):
    """The reviewed score of a passing run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    questions_sha256: str
    found: int
    total: int
    # For the reviewer; the gate counts.
    not_found: tuple[str, ...]


def load_baseline(path: Path = BASELINE) -> SearchBaseline | None:
    """The committed Baseline, or None before the first one."""
    if not path.is_file():
        return None
    return SearchBaseline.model_validate_json(path.read_bytes())


def save_baseline(score: SearchScore, path: Path = BASELINE) -> None:
    """Make a passing run the Baseline, for a reviewed pull request."""
    baseline = SearchBaseline(
        run_id=score.run_id,
        questions_sha256=score.questions_sha256,
        found=score.found,
        total=score.total,
        not_found=tuple(q.question_id for q in score.questions if not q.is_found),
    )
    path.write_text(baseline.model_dump_json(indent=2) + "\n")


def why_not_comparable(
    baseline: SearchBaseline | None, questions_sha256: str
) -> str | None:
    """Why the run can't be compared, and what to do about it; None if it can."""
    remedy = (
        "start a run with --update-baseline, and commit the"
        f" {BASELINE.name} it writes in a reviewed pull request"
    )
    if baseline is None:
        return f"the Policy search has no Baseline yet: {remedy}"
    if baseline.questions_sha256 != questions_sha256:
        return f"the Baseline was scored on other Policy questions: {remedy}"
    return None


def judge(
    score: SearchScore, baseline: SearchBaseline | None, *, is_new_baseline: bool
) -> Verdict:
    """Apply the rules.

    Args:
        score: the run.
        baseline: the committed one, if any.
        is_new_baseline: the run is to replace it. It still has to pass against the
            old one, unless there is none or it is of other questions.
    """
    failures = [
        f"{question.question_id}: the search failed: {question.failed}"
        for question in score.questions
        if question.failed is not None
    ]
    notes: list[str] = []
    obstacle = why_not_comparable(baseline, score.questions_sha256)
    if baseline is None or obstacle is not None:
        if is_new_baseline:
            notes.append("Compared with nothing: this run is to become the Baseline.")
        else:
            failures.append(f"the run was compared with nothing: {obstacle}")
    elif baseline.found - score.found > _QUESTIONS_BELOW:
        failures.append(
            f"{score.found} of {score.total} questions got every clause they need,"
            f" more than {_QUESTIONS_BELOW} below the Baseline's {baseline.found}"
        )
    return Verdict(failures=tuple(failures), notes=tuple(notes))

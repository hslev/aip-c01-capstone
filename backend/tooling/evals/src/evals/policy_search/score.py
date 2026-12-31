"""Score a recorded run: how many questions got every clause they need."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from evals.policy_search.judging import JudgeScores, read_judged
from evals.score import OtherGoldenSetError

if TYPE_CHECKING:
    from evals.policy_search.questions import PolicyQuestion, QuestionSet
    from evals.policy_search.recording import RecordedSearchRun, SearchResult

# As many as the agent will see.
TOP = 5


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class QuestionScore(_Model):
    """One question."""

    question_id: str
    question: str
    # Why there is no result: the search's error category, or that it wasn't asked.
    failed: str | None
    # The needs nothing met, each with every clause that would have done.
    missing: tuple[tuple[str, ...], ...]
    # The best five, so that a reader sees what came instead.
    passages: tuple[str, ...]

    @property
    def is_found(self) -> bool:
        """Whether every clause it needs is among the best five passages."""
        return self.failed is None and not self.missing


class SearchScore(_Model):
    """A whole run."""

    run_id: str
    questions_sha256: str
    found: int
    total: int
    questions: tuple[QuestionScore, ...]
    # None until the judge's job is done.
    judge: JudgeScores | None


def score_searches(golden: QuestionSet, run: RecordedSearchRun) -> SearchScore:
    """Judge every question of the Golden Set, asked or not.

    Raises:
        OtherGoldenSetError: the recordings are of other questions.
    """
    if run.info.questions_sha256 != golden.questions_sha256:
        raise OtherGoldenSetError
    scores = tuple(
        _score(question, run.results.get(question.id)) for question in golden.questions
    )
    return SearchScore(
        run_id=run.info.run_id,
        questions_sha256=run.info.questions_sha256,
        found=sum(score.is_found for score in scores),
        total=len(scores),
        questions=scores,
        judge=None if run.judged is None else read_judged(run.judged),
    )


def _score(question: PolicyQuestion, result: SearchResult | None) -> QuestionScore:
    best = () if result is None else result.passages[:TOP]
    found = {clause_id for passage in best for clause_id in passage.clause_ids}
    return QuestionScore(
        question_id=question.id,
        question=question.question,
        failed="it wasn't asked" if result is None else result.failed,
        missing=tuple(
            alternatives
            for alternatives in question.clauses.required
            if found.isdisjoint(alternatives)
        ),
        passages=tuple(passage.id for passage in best),
    )

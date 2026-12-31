"""What the judge is asked, and what it answered.

The judge is a Bedrock evaluation job of the retrieve-only kind, on the passages we
recorded. Its two scores are reported and never gate a run.
"""

import json
from fractions import Fraction
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

    from evals.policy_search.questions import PolicyQuestion
    from evals.policy_search.recording import SearchResult

RELEVANCE = "Builtin.ContextRelevance"
COVERAGE = "Builtin.ContextCoverage"
METRICS = (RELEVANCE, COVERAGE)
# The job wants a name for where the passages come from.
SOURCE = "policy-search"


class JudgeScores(BaseModel):
    """The two averages, from 0 to 1, over the questions that got a score."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    context_relevance: float
    context_coverage: float
    # The lower of the two metrics' counts.
    questions: int


def judge_input(
    questions: Iterable[PolicyQuestion], results: Mapping[str, SearchResult]
) -> str:
    """One JSON line for every question that found something."""
    return "".join(
        json.dumps(_turn(question, results[question.id])) + "\n"
        for question in questions
        if question.id in results and results[question.id].passages
    )


def read_judged(output: str) -> JudgeScores | None:
    """The averages in a job's output, or None if it has no such scores.

    AWS documents the console's report but not this file. So this looks for the
    metrics by name wherever they are, and the raw file is kept in the run's folder.
    """
    scores: dict[str, list[Fraction]] = {metric: [] for metric in METRICS}
    for line in output.splitlines():
        try:
            read = json.loads(line)
        except ValueError:
            continue
        for metric, value in _metrics(read):
            if metric in scores:
                scores[metric].append(value)
    if not all(scores.values()):
        return None
    return JudgeScores(
        context_relevance=_average(scores[RELEVANCE]),
        context_coverage=_average(scores[COVERAGE]),
        questions=min(len(values) for values in scores.values()),
    )


def _turn(question: PolicyQuestion, result: SearchResult) -> dict[str, object]:
    found = [{"content": {"text": passage.text}} for passage in result.passages]
    return {
        "conversationTurns": [
            {
                "prompt": {"content": [{"text": question.question}]},
                "referenceResponses": [{"content": [{"text": question.answer}]}],
                "output": {
                    "knowledgeBaseIdentifier": SOURCE,
                    "retrievedResults": {"retrievalResults": found},
                },
            }
        ]
    }


def _metrics(part: Any) -> Iterator[tuple[str, Fraction]]:  # noqa: ANN401 -- any JSON (expires 2027-12-31)
    if isinstance(part, list):
        for each in part:
            yield from _metrics(each)
    elif isinstance(part, dict):
        name, value = part.get("metricName"), part.get("result")
        if (
            isinstance(name, str)
            and isinstance(value, int | float)
            and not isinstance(value, bool)
        ):
            yield name, Fraction(value)
        for each in part.values():
            yield from _metrics(each)


def _average(values: list[Fraction]) -> float:
    return round(float(sum(values) / len(values)), 3)

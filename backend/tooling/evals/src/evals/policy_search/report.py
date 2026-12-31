"""A Policy search score as Markdown."""

from typing import TYPE_CHECKING

from evals.report import bullets, table

if TYPE_CHECKING:
    from evals.gate import Verdict
    from evals.policy_search.score import QuestionScore, SearchScore


def report(score: SearchScore, verdict: Verdict, *, judge_note: str) -> str:
    """The verdict first, then the judge's averages, then what wasn't found."""
    sections = [
        f"# Eval Run {score.run_id}: {'passed' if verdict.is_passed else 'FAILED'}",
        f"{score.found} of {score.total} Policy questions got every clause they need"
        " in the best five passages.",
        bullets("## Why it failed", verdict.failures),
        bullets("## Notes", verdict.notes),
        "## Judge",
        _judge(score, judge_note),
    ]
    not_found = [question for question in score.questions if not question.is_found]
    if not_found:
        sections += [
            "## Not found",
            table(
                ("Question", "Text", "Missing", "Best passages"),
                (_row(question) for question in not_found),
            ),
        ]
    return "\n\n".join(section for section in sections if section) + "\n"


def _judge(score: SearchScore, note: str) -> str:
    if score.judge is None:
        return note
    averages = table(
        ("Metric", "Average"),
        (
            ("ContextRelevance", f"{score.judge.context_relevance:.2f}"),
            ("ContextCoverage", f"{score.judge.context_coverage:.2f}"),
        ),
    )
    return (
        f"Reported only, never gated. {score.judge.questions} questions judged.\n\n"
        f"{averages}"
    )


def _row(question: QuestionScore) -> tuple[str, ...]:
    missing = "; ".join(" or ".join(clauses) for clauses in question.missing)
    return (
        question.question_id,
        question.question,
        question.failed or missing,
        ", ".join(question.passages) or "-",
    )

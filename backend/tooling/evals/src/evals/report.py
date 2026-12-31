"""A score as Markdown, for the terminal and the workflow's summary page."""

from collections import Counter
from typing import TYPE_CHECKING

from evals.comparison import Outcome

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from evals.gate import Verdict
    from evals.score import Score, Tally

_UNGATED = "handwritten/heavy"


def report(score: Score, verdict: Verdict) -> str:
    """The verdict first, then the numbers behind it."""
    kind = "full" if score.is_full else "partial"
    sections = [
        f"# Eval Run {score.run_id}: {'passed' if verdict.is_passed else 'FAILED'}",
        f"{len(score.cases)} documents ({kind} run).",
        bullets("## Why it failed", verdict.failures),
        bullets("## Notes", (*verdict.notes, *_notes(score))),
        "## Accuracy",
        table(
            ("Fields", "Right", "Accuracy"),
            (
                ("all", *_cells(score.overall)),
                (f"gated (without {_UNGATED})", *_cells(score.gated)),
            ),
        ),
        _by_outcome("Layout/noise", score.cells, score.cell_outcomes),
        _by_outcome("Field", score.fields, score.field_outcomes),
        "## Handling",
        table(
            ("Check", "Passed"),
            (
                *(
                    (f"defect: {kind}", f"{tally.right} of {tally.total}")
                    for kind, tally in score.defects.items()
                ),
                (
                    "corrected Review",
                    f"{score.submissions.right} of {score.submissions.total}",
                ),
            ),
        ),
        f"False warnings on clean documents: {score.false_warnings}.",
        "## Needs attention",
        "Reported only, to tune the 80 % threshold.",
        table(
            ("Fields", "Flagged", "Share"),
            (
                ("read wrongly", *_cells(score.flag_recall)),
                ("values read rightly", *_cells(score.false_flags)),
            ),
        ),
    ]
    return "\n\n".join(section for section in sections if section) + "\n"


def _notes(score: Score) -> Iterable[str]:
    for case in score.cases:
        if case.pii is None:
            continue
        if case.pii.near:
            yield (
                f"{case.case_id}: the redacted copy shows something close to"
                f" {', '.join(case.pii.near)}. Look at the recording."
            )
        if case.pii.status == "skipped" and case.defect != "decoy":
            yield f"{case.case_id}: no redacted copy to check, as its Claim says"


def _by_outcome[Name: str](
    title: str,
    tallies: Mapping[Name, Tally],
    outcomes: Mapping[Name, Mapping[Outcome, int]],
) -> str:
    return table(
        (title, "Right", "Accuracy", *Outcome),
        (
            (
                f"{name} (not gated)" if name == _UNGATED else name,
                *_cells(tally),
                *(str(Counter(outcomes[name])[outcome]) for outcome in Outcome),
            )
            for name, tally in tallies.items()
        ),
    )


def _cells(tally: Tally) -> tuple[str, str]:
    share = "-" if tally.accuracy is None else f"{tally.accuracy:.1%}"
    return f"{tally.right} of {tally.total}", share


def bullets(title: str, lines: tuple[str, ...]) -> str:
    """A titled list, or nothing when there is nothing to list."""
    return "\n".join([title, "", *(f"- {line}" for line in lines)]) if lines else ""


def table(head: tuple[str, ...], rows: Iterable[tuple[str, ...]]) -> str:
    """A Markdown table."""
    lines = (head, ("---",) * len(head), *rows)
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)

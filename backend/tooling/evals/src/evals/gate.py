"""Does a run pass? Most rules are absolute; two ask for a Baseline to compare with."""

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from contracts.claims_handling.api import FieldKey
from evals.golden_set import PROOF_OF_LOSS
from evals.score import Tally

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from evals.score import CaseScore, Score

BASELINE = PROOF_OF_LOSS / "baseline.json"

_POINTS_BELOW = Fraction(2, 100)
_CASES_BELOW = 2


class Baseline(BaseModel):
    """The reviewed score of a passing full Eval Run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    manifest_sha256: str
    gated: Tally
    gated_fields: dict[FieldKey, Tally]
    false_warnings: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Verdict:
    """Why a run fails, and what a reader has to know about one that doesn't."""

    failures: tuple[str, ...]
    notes: tuple[str, ...]

    @property
    def is_passed(self) -> bool:
        """Whether nothing failed."""
        return not self.failures


def load_baseline(path: Path = BASELINE) -> Baseline | None:
    """The committed Baseline, or None before the first one."""
    if not path.is_file():
        return None
    return Baseline.model_validate_json(path.read_bytes())


def save_baseline(score: Score, path: Path = BASELINE) -> None:
    """Make a passing full run the Baseline, for a reviewed pull request."""
    baseline = Baseline(
        run_id=score.run_id,
        manifest_sha256=score.manifest_sha256,
        gated=score.gated,
        gated_fields=score.gated_fields,
        false_warnings=score.false_warnings,
    )
    path.write_text(baseline.model_dump_json(indent=2) + "\n")


def why_not_comparable(baseline: Baseline | None, manifest_sha256: str) -> str | None:
    """Why no accuracy can be compared, and what to do about it; None if it can."""
    remedy = (
        "start a full run with --update-baseline, and commit the baseline.json it"
        " writes in a reviewed pull request"
    )
    if baseline is None:
        return f"there is no Baseline yet: {remedy}"
    if baseline.manifest_sha256 != manifest_sha256:
        return (
            "the Baseline was scored on another Golden Set (the manifest's hash"
            f" differs): {remedy}"
        )
    return None


def judge(score: Score, baseline: Baseline | None, *, is_new_baseline: bool) -> Verdict:
    """Apply every rule that fits the run.

    Args:
        score: the run.
        baseline: the committed one, if any.
        is_new_baseline: the run is to replace it, so it isn't compared with it.
    """
    failures = [failure for case in score.cases for failure in _absolute(case)]
    notes: list[str] = []
    obstacle = why_not_comparable(baseline, score.manifest_sha256)
    if is_new_baseline:
        if not score.is_full:
            failures.append("only a full run can become the Baseline")
        notes.append("Not compared with a Baseline: this run is to become the new one.")
    elif baseline is None or obstacle is not None:
        if score.is_full:
            failures.append(f"accuracy was compared with nothing: {obstacle}")
        else:
            notes.append(
                "False warnings weren't compared with a Baseline, and accuracy never"
                f" is in a partial run: {obstacle}."
            )
    else:
        failures += _compared(score, baseline)
        if not score.is_full:
            notes.append("A partial run's accuracy isn't compared with the Baseline.")
    return Verdict(failures=tuple(failures), notes=tuple(notes))


def _absolute(case: CaseScore) -> Iterator[str]:
    if case.unfinished is not None:
        yield f"{case.case_id}: didn't finish: {case.unfinished}"
        return
    if case.pii is not None and case.pii.exact:
        yield f"{case.case_id}: the redacted copy shows {', '.join(case.pii.exact)}"
    if case.pii is not None and case.pii.status == "missing":
        yield f"{case.case_id}: there is no redacted copy, and nothing says why"
    if case.handling_failure is not None:
        yield f"{case.case_id}: {case.handling_failure}"
    if case.submission_failure is not None:
        yield f"{case.case_id}: {case.submission_failure}"


def _compared(score: Score, baseline: Baseline) -> Iterator[str]:
    if score.false_warnings > baseline.false_warnings:
        yield (
            f"{score.false_warnings} false warnings on clean documents, and"
            f" {baseline.false_warnings} in the Baseline"
        )
    if not score.is_full:
        return
    # Without a single finished case there is nothing to divide by.
    exact = score.gated.exact if score.gated.total else Fraction(0)
    if baseline.gated.exact - exact > _POINTS_BELOW:
        yield (
            f"gated accuracy is {float(exact):.1%}, more than 2 points below the"
            f" Baseline's {float(baseline.gated.exact):.1%}"
        )
    for key, before in baseline.gated_fields.items():
        now = score.gated_fields[key]
        if before.right - now.right > _CASES_BELOW:
            yield (
                f"{key} is right in {now.right} of {now.total} gated cases, more than"
                f" 2 below the Baseline's {before.right} of {before.total}"
            )

"""Score a recorded run against the Golden Set, offline.

A score names fields and cases, never a value from a document.
"""

from collections import Counter
from fractions import Fraction
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, computed_field

from contracts.claims_handling.api import FieldKey
from evals.comparison import Outcome, compare
from evals.golden_set import DefectKind, Layout, Noise
from evals.handling import handling_failure
from evals.pii import find_leaks
from evals.review import fields_read, submission_failure

if TYPE_CHECKING:
    from collections.abc import Iterable

    from evals.golden_set import GoldenCase, GoldenSet
    from evals.recording import CaseRecording, RecordedRun

# Below this the web client asks the Adjuster to look.
_LOW_CONFIDENCE = 0.8


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Tally(BaseModel):
    """How many of how many."""

    # `accuracy` is written for the reader, and worked out again when read back.
    model_config = ConfigDict(frozen=True, extra="ignore")

    right: int
    total: int

    @computed_field
    @property
    def accuracy(self) -> float | None:
        """From 0 to 1; None of nothing."""
        return float(self.exact) if self.total else None

    @property
    def exact(self) -> Fraction:
        """For comparing: 2 points below must not depend on rounding."""
        return Fraction(self.right, self.total)


class PiiCheck(_Model):
    """What the Redacted Copy still shows."""

    # Skipped is reported; missing fails.
    status: Literal["checked", "skipped", "missing"]
    exact: tuple[FieldKey, ...] = ()
    near: tuple[FieldKey, ...] = ()


class CaseScore(_Model):
    """One document."""

    case_id: str
    layout: Layout
    noise: Noise
    defect: DefectKind | None
    # Why there is nothing else here.
    unfinished: str | None = None
    # Empty for the decoy, which has no field to read.
    fields: dict[FieldKey, Outcome] = {}
    # Blank, or read with low confidence, as #104 defines the two signals below. The web
    # client marks fewer of them: a blank only if it is required or was unparsable.
    flagged: tuple[FieldKey, ...] = ()
    warnings: int = 0
    handling_failure: str | None = None
    submission_failure: str | None = None
    pii: PiiCheck | None = None


class Score(_Model):
    """A whole run."""

    run_id: str
    manifest_sha256: str
    # Whether every case of the Golden Set was in it.
    is_full: bool
    overall: Tally
    # Without handwriting under heavy noise.
    gated: Tally
    gated_fields: dict[FieldKey, Tally]
    fields: dict[FieldKey, Tally]
    field_outcomes: dict[FieldKey, dict[Outcome, int]]
    # By layout and noise, such as `typed/none`.
    cells: dict[str, Tally]
    cell_outcomes: dict[str, dict[Outcome, int]]
    defects: dict[DefectKind, Tally]
    submissions: Tally
    # On the cases with nothing wrong on them.
    false_warnings: int
    # Of the fields read wrongly, those that are flagged.
    flag_recall: Tally
    # Of the values read rightly, those that are flagged for nothing. Without the
    # rightly blank ones, which say nothing about the confidence threshold.
    false_flags: Tally
    cases: tuple[CaseScore, ...]


class OtherGoldenSetError(Exception):
    """The run was recorded on another Golden Set than this checkout's."""

    def __init__(self) -> None:
        """Say what to do."""
        super().__init__(
            "the run was recorded on another Golden Set: check out the commit it ran on"
        )


def score_run(golden: GoldenSet, run: RecordedRun) -> Score:
    """Judge every recorded case.

    Raises:
        OtherGoldenSetError: the recordings are of other documents.
    """
    if run.info.manifest_sha256 != golden.manifest_sha256:
        raise OtherGoldenSetError
    chosen = [case for case in golden.cases if case.id in run.cases]
    scores = tuple(_score_case(case, run) for case in chosen)
    gated = {case.id for case in chosen if case.is_gated}
    finished = [score for score in scores if score.unfinished is None]
    read = [(score, key, outcome) for score in finished
            for key, outcome in score.fields.items()]  # fmt: skip
    keys = tuple(golden.cases[0].record.fields)
    cells = tuple(dict.fromkeys(_cell(score) for score in scores))
    by_field = {key: [o for _, k, o in read if k == key] for key in keys}
    by_cell = {cell: [o for s, _, o in read if _cell(s) == cell] for cell in cells}
    is_flagged = [(outcome, key in s.flagged) for s, key, outcome in read]
    return Score(
        run_id=run.info.run_id,
        manifest_sha256=run.info.manifest_sha256,
        is_full=set(run.cases) == {case.id for case in golden.cases},
        overall=_tally(o.is_right for _, _, o in read),
        gated=_tally(o.is_right for s, _, o in read if s.case_id in gated),
        gated_fields={
            key: _tally(
                o.is_right for s, k, o in read if k == key and s.case_id in gated
            )
            for key in keys
        },
        fields={key: _tally(o.is_right for o in by_field[key]) for key in keys},
        field_outcomes={key: dict(Counter(by_field[key])) for key in keys},
        cells={cell: _tally(o.is_right for o in by_cell[cell]) for cell in cells},
        cell_outcomes={cell: dict(Counter(by_cell[cell])) for cell in cells},
        defects={
            kind: _tally(
                s.unfinished is None and s.handling_failure is None
                for s in scores
                if s.defect == kind
            )
            for kind in dict.fromkeys(s.defect for s in scores)
            if kind is not None
        },
        submissions=_tally(
            s.unfinished is None and s.submission_failure is None for s in scores
        ),
        false_warnings=sum(s.warnings for s in finished if s.defect is None),
        flag_recall=_tally(flagged for o, flagged in is_flagged if not o.is_right),
        false_flags=_tally(
            flagged for o, flagged in is_flagged if o is Outcome.CORRECT
        ),
        cases=scores,
    )


def _score_case(case: GoldenCase, run: RecordedRun) -> CaseScore:
    recording = run.cases[case.id]
    detail, submission = recording.detail, recording.submission
    if recording.unfinished is not None or detail is None or submission is None:
        return CaseScore(
            case_id=case.id,
            layout=case.record.layout,
            noise=case.record.noise,
            defect=case.kind,
            unfinished=recording.unfinished or "the recording is incomplete",
        )
    first = run.cases.get(case.duplicate_of or "")
    read = fields_read(detail)
    is_decoy = case.record.document_kind == "decoy"
    return CaseScore(
        case_id=case.id,
        layout=case.record.layout,
        noise=case.record.noise,
        defect=case.kind,
        fields={}
        if is_decoy
        else {
            key: compare(key, truth, read.get(key))
            for key, truth in case.record.fields.items()
        },
        flagged=tuple(
            key
            for key in case.record.fields
            if (field := read.get(key)) is None
            or field.normalised is None
            or field.confidence is None
            or field.confidence < _LOW_CONFIDENCE
        ),
        warnings=len(detail.warnings),
        handling_failure=handling_failure(
            case,
            detail,
            first_claim_number=None
            if first is None or first.detail is None
            else first.detail.claim_number,
        ),
        submission_failure=submission_failure(case, submission),
        pii=_check_pii(case, recording),
    )


def _check_pii(case: GoldenCase, recording: CaseRecording) -> PiiCheck:
    if recording.redacted_copy is not None:
        leaks = find_leaks(recording.redacted_copy, case.record.fields)
        return PiiCheck(status="checked", exact=leaks.exact, near=leaks.near)
    detail = recording.detail
    # A document that wasn't read has no text to redact; the Adjuster is told when
    # the redaction itself failed.
    is_known = detail is not None and (
        detail.redaction_failed or detail.extraction_failure is not None
    )
    return PiiCheck(status="skipped" if is_known else "missing")


def _cell(score: CaseScore) -> str:
    return f"{score.layout}/{score.noise}"


def _tally(rights: Iterable[bool]) -> Tally:
    counted = Counter(rights)
    return Tally(right=counted[True], total=counted.total())

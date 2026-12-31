"""A recorded run made up from the Source Records.

No Eval Run has happened yet, so these are the answers the API's contract describes
for a perfect extraction, not recordings of the deployed system.
"""

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from contracts.claims_handling.api import (
    ClaimDetail,
    ClaimField,
    ClaimWarning,
    LikelyDuplicate,
    ProblemError,
)
from evals.golden_set import load_golden_set
from evals.recording import CaseRecording, RecordedRun, RunInfo, Submission

if TYPE_CHECKING:
    from collections.abc import Mapping

    from contracts.claims_handling.api import FieldKey
    from evals.golden_set import GoldenCase, Subset

GOLDEN = load_golden_set()
NOW = datetime(2026, 12, 24, 9, tzinfo=UTC)

# Written down by hand from the documents, so that no rule of evals is repeated here.
_WARNINGS: dict[str, ClaimWarning] = {
    "pol-005": ClaimWarning(check="net_amount_mismatch", fields=["net_amount_claimed"]),
    "pol-014": ClaimWarning(check="signed_before_loss", fields=["date_signed"]),
    "pol-018": ClaimWarning(
        check="claimed_above_coverage", fields=["coverage_a.amount_claimed"]
    ),
    "pol-025": ClaimWarning(check="unsigned", fields=["signature_present"]),
}
_REFUSED: dict[str, tuple[str, ...]] = {
    "pol-004": (
        "policy_number",
        "policyholder_name",
        "property_state",
        "date_of_loss",
        "net_amount_claimed",
    ),
    "pol-008": ("date_of_loss",),
    "pol-009": ("net_amount_claimed",),
    "pol-028": ("policy_number",),
}
_DUPLICATES = {"pol-029": "pol-017", "pol-036": "pol-002"}


def case_of(case_id: str) -> GoldenCase:
    """One case of the Golden Set."""
    return next(case for case in GOLDEN.cases if case.id == case_id)


def claim_number(case_id: str) -> str:
    """The Claim of this case in every made-up run."""
    return f"CLM-2026-{case_id.removeprefix('pol-').zfill(6)}"


def perfect_detail(case: GoldenCase) -> ClaimDetail:
    """The Claim in Awaiting Review when every field was read as it is."""
    is_decoy = case.id == "pol-004"
    number = int(case.id.removeprefix("pol-"))
    first = _DUPLICATES.get(case.id)
    return ClaimDetail(
        claim_id=UUID(int=number),
        claim_number=claim_number(case.id),
        state="awaiting_review",
        opened_by="upload",
        opened_at=NOW,
        policyholder_name=None,
        fields=[]
        if is_decoy
        else [
            ClaimField(
                field=key,
                origin="extraction",
                raw=truth.printed,
                normalised=truth.value,
                confidence=None if truth.printed is None else 0.95,
                boxes=[],
            )
            for key, truth in case.record.fields.items()
        ],
        reviewed=[],
        required_fields=[],
        warnings=[_WARNINGS[case.id]] if case.id in _WARNINGS else [],
        extraction_failure="not_a_proof_of_loss" if is_decoy else None,
        redaction_failed=False,
        document=None,
        upload_id=UUID(int=1000 + number),
        likely_duplicate=None
        if first is None
        else LikelyDuplicate(claim_number=claim_number(first), opener="Evals Adjuster"),
    )


def perfect_submission(case: GoldenCase) -> Submission:
    """The API's answer to the corrected Review."""
    refused = _REFUSED.get(case.id, ())
    if not refused:
        return Submission(status=200, state="reviewed")
    return Submission(
        status=422,
        errors=tuple(
            ProblemError(path=f"/fields/{field}", code="required") for field in refused
        ),
    )


def perfect_case(case: GoldenCase) -> CaseRecording:
    """Everything as it should be."""
    return CaseRecording(
        case_id=case.id,
        detail=perfect_detail(case),
        submission=perfect_submission(case),
        redacted_copy=None
        if case.id == "pol-004"
        else "PROOF OF LOSS [NAME] [ADDRESS] [PHONE] [EMAIL] [NFIP_POLICY_NUMBER]",
    )


def perfect_run(
    subset: Subset = "full", *, instead: Mapping[str, CaseRecording] | None = None
) -> RecordedRun:
    """A run in which only the cases given ``instead`` aren't perfect."""
    cases = {case.id: perfect_case(case) for case in GOLDEN.select(subset)}
    return RecordedRun(
        info=RunInfo(
            run_id="made-up",
            started_at=NOW,
            manifest_sha256=GOLDEN.manifest_sha256,
            case_ids=tuple(cases),
        ),
        cases={**cases, **(instead or {})},
    )


def with_detail(case_id: str, **changes: object) -> CaseRecording:
    """A perfect case whose Claim is different in one thing."""
    recording = perfect_case(case_of(case_id))
    assert recording.detail is not None
    detail = recording.detail.model_copy(update=changes)
    return recording.model_copy(update={"detail": detail})


def with_field(
    case_id: str, key: FieldKey, normalised: str | None, *, confidence: float = 0.95
) -> CaseRecording:
    """A perfect case in which one field was read as something else."""
    recording = perfect_case(case_of(case_id))
    assert recording.detail is not None
    return with_detail(
        case_id,
        fields=[
            field.model_copy(
                update={
                    "raw": normalised,
                    "normalised": normalised,
                    "confidence": confidence,
                }
            )
            if field.field == key
            else field
            for field in recording.detail.fields
        ],
    )

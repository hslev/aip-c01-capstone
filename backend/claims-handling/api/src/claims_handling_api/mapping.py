"""Between the contract's models and the use cases' types."""

from typing import TYPE_CHECKING

from claims_handling.application import (
    REQUIRED_FIELDS,
    ClaimId,
    FieldDecision,
    FieldKey,
    OpenClaimByForm,
    OpenClaimByUpload,
    ReviewSubmission,
    UploadId,
)
from contracts.claims_handling.api import (
    ClaimDetail,
    ClaimField,
    ClaimSummary,
    ClaimWarning,
    CorrectFieldRequest,
    DocumentLink,
    LikelyDuplicate,
    OpenClaimByFormRequest,
    OpenClaimByUploadRequest,
    PageBox,
    ReviewedField,
)

if TYPE_CHECKING:
    from uuid import UUID

    from claims_handling.application import AdjusterId, Claim, FieldValue
    from claims_handling.application import ClaimDetail as KnownClaim
    from claims_handling_api.app import Caller
    from contracts.claims_handling.api import SubmitReviewRequest


def to_command(
    request: OpenClaimByFormRequest | OpenClaimByUploadRequest,
    me: Caller,
    idempotency_key: str,
) -> OpenClaimByForm | OpenClaimByUpload:
    """The command for either way of opening a Claim."""
    match request:
        case OpenClaimByFormRequest():
            return OpenClaimByForm(
                caller=me.id,
                caller_name=me.display_name,
                idempotency_key=idempotency_key,
                policy_number=request.policy_number,
                date_of_loss=request.date_of_loss,
                region=request.region,
            )
        case OpenClaimByUploadRequest():
            return OpenClaimByUpload(
                caller=me.id,
                caller_name=me.display_name,
                idempotency_key=idempotency_key,
            )


def to_submission(
    request: SubmitReviewRequest, *, caller: AdjusterId, claim_id: UUID
) -> ReviewSubmission:
    """The command, with a correction for each field that isn't accepted."""
    return ReviewSubmission(
        caller=caller,
        claim_id=ClaimId(claim_id),
        decisions=tuple(
            FieldDecision(
                key=FieldKey(key),
                correction=decision.value
                if isinstance(decision, CorrectFieldRequest)
                else None,
            )
            for key, decision in request.fields.items()
        ),
        upload_id=None if request.upload_id is None else UploadId(request.upload_id),
        is_duplicate_acknowledged=request.duplicate_acknowledged,
    )


def to_detail(known: KnownClaim) -> ClaimDetail:
    """The answer for one Claim."""
    return ClaimDetail(
        **summary_of(known.claim).model_dump(),
        fields=[_to_field(value) for value in known.fields],
        reviewed=[
            ReviewedField(
                field=field.key.value, decision=field.decision.value, value=field.value
            )
            for field in known.reviewed
        ],
        required_fields=[key.value for key in FieldKey if key in REQUIRED_FIELDS],
        warnings=[
            ClaimWarning(
                check=warning.check.value, fields=[key.value for key in warning.fields]
            )
            for warning in known.warnings
        ],
        extraction_failure=None if known.failure is None else known.failure.value,
        document=None
        if known.document is None
        else DocumentLink(url=known.document.url, expires_at=known.document.expires_at),
        upload_id=known.claim.current_upload_id,
        likely_duplicate=None
        if known.likely_duplicate is None
        else LikelyDuplicate(
            claim_number=str(known.likely_duplicate.number),
            opener=known.likely_duplicate.opened_by,
        ),
    )


def _to_field(value: FieldValue) -> ClaimField:
    return ClaimField(
        field=value.key.value,
        origin=value.origin.value,
        raw=value.raw,
        normalised=value.normalised,
        confidence=None if value.confidence is None else float(value.confidence),
        boxes=[
            PageBox(
                page=box.page,
                left=box.left,
                top=box.top,
                width=box.width,
                height=box.height,
            )
            for box in value.boxes
        ],
    )


def summary_of(claim: Claim) -> ClaimSummary:
    """The part of a Claim that every answer about it has."""
    return ClaimSummary(
        claim_id=claim.id,
        claim_number=str(claim.number),
        state=claim.state.value,
        opened_by=claim.opened_via.value,
        opened_at=claim.opened_at,
        policyholder_name=claim.policyholder_name,
    )

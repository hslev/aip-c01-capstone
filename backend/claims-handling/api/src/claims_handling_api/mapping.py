"""Between the contract's models and the use cases' types."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from claims_handling.application import (
    REQUIRED_FIELDS,
    AdjusterId,
    BelowFloorLimits,
    BuildingType,
    ClaimId,
    DamagedItem,
    DamagedItemId,
    FieldDecision,
    FieldKey,
    InvalidDamagedItemError,
    ItemLocation,
    Occupancy,
    OpenClaimByForm,
    OpenClaimByUpload,
    ReviewSubmission,
    SettlementFacts,
    SheetReplacement,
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
    Settlement,
)
from contracts.claims_handling.api import DamagedItem as DamagedItemAnswer
from contracts.claims_handling.api import SettlementFacts as SettlementFactsAnswer
from contracts.claims_handling.api import SettlementSheet as SettlementSheetAnswer

if TYPE_CHECKING:
    from collections.abc import Mapping
    from uuid import UUID

    from claims_handling.application import Claim, FieldValue, SettlementSheet
    from claims_handling.application import ClaimDetail as KnownClaim
    from contracts.claims_handling.api import (
        DamagedItemRequest,
        ReplaceSettlementSheetRequest,
        SettlementFactsRequest,
        SubmitReviewRequest,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Caller:
    """The Adjuster the ID token names."""

    id: AdjusterId
    display_name: str

    @classmethod
    def from_claims(cls, claims: Mapping[str, Any]) -> Caller:
        """Read the token's claims, which the gateway has already verified."""
        return cls(
            id=AdjusterId(claims["sub"]),
            display_name=claims.get("name") or claims["email"],
        )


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


def to_sheet_replacement(
    request: ReplaceSettlementSheetRequest, *, caller: AdjusterId, claim_id: UUID
) -> SheetReplacement:
    """The command, with everything the sheet should say."""
    return SheetReplacement(
        caller=caller,
        claim_id=ClaimId(claim_id),
        seen_revision=request.revision,
        items=tuple(
            _to_item(item, position) for position, item in enumerate(request.items)
        ),
        facts=_to_facts(request.facts),
    )


def _to_item(item: DamagedItemRequest, position: int) -> DamagedItem:
    try:
        return DamagedItem(
            id=DamagedItemId(item.id),
            description=item.description,
            location=ItemLocation(item.location),
            replacement_cost_cents=item.replacement_cost_cents,
            age_years=item.age_years,
            condition_note=item.condition_note,
        )
    except InvalidDamagedItemError as error:
        # An item doesn't know its place in the request, and the page needs it.
        raise InvalidDamagedItemError(
            problems=tuple(
                replace(problem, field=f"items/{position}/{problem.field}")
                for problem in error.problems
            )
        ) from error


def _to_facts(facts: SettlementFactsRequest) -> SettlementFacts:
    return SettlementFacts(
        full_replacement_cost_cents=facts.full_replacement_cost_cents,
        below_floor_limits=BelowFloorLimits(facts.below_floor_limits),
        coverage_a_limit_cents=facts.coverage_a_limit_cents,
        coverage_a_deductible_cents=facts.coverage_a_deductible_cents,
        coverage_b_limit_cents=facts.coverage_b_limit_cents,
        coverage_b_deductible_cents=facts.coverage_b_deductible_cents,
        building_type=None
        if facts.building_type is None
        else BuildingType(facts.building_type),
        occupancy=None if facts.occupancy is None else Occupancy(facts.occupancy),
    )


def to_settlement(sheet: SettlementSheet) -> Settlement:
    """The answer about settling one Claim."""
    facts = sheet.contents.facts
    return Settlement(
        sheet=SettlementSheetAnswer(
            revision=sheet.revision,
            items=[
                DamagedItemAnswer(
                    id=item.id,
                    description=item.description,
                    location=item.location.value,
                    replacement_cost_cents=item.replacement_cost_cents,
                    age_years=item.age_years,
                    condition_note=item.condition_note,
                )
                for item in sheet.contents.items
            ],
            facts=SettlementFactsAnswer(
                full_replacement_cost_cents=facts.full_replacement_cost_cents,
                below_floor_limits=facts.below_floor_limits.value,
                coverage_a_limit_cents=facts.coverage_a_limit_cents,
                coverage_a_deductible_cents=facts.coverage_a_deductible_cents,
                coverage_b_limit_cents=facts.coverage_b_limit_cents,
                coverage_b_deductible_cents=facts.coverage_b_deductible_cents,
                building_type=None
                if facts.building_type is None
                else facts.building_type.value,
                occupancy=None if facts.occupancy is None else facts.occupancy.value,
            ),
        ),
        warnings=[],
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
        redaction_failed=known.claim.has_redaction_failed,
        document=None
        if known.document is None
        else DocumentLink(url=known.document.url, expires_at=known.document.expires_at),
        upload_id=known.claim.current_upload_id,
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
        likely_duplicate=None
        if claim.likely_duplicate is None
        else LikelyDuplicate(
            claim_number=str(claim.likely_duplicate.number),
            opener=claim.likely_duplicate.opened_by,
        ),
    )

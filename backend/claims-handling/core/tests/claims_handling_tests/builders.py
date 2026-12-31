"""Valid Claims Handling objects, with any part overridable."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, TypedDict, Unpack

from claims_handling.application import OpenClaimByForm, OpenClaimByUpload
from claims_handling.domain import (
    BLANK_FACTS,
    Adjuster,
    AdjusterId,
    BuildingType,
    Claim,
    ClaimFacts,
    ClaimId,
    ClauseId,
    Coverage,
    DamagedItem,
    DamagedItemId,
    Extraction,
    ExtractionFailure,
    FailedExtraction,
    FieldDecision,
    FieldKey,
    ItemClass,
    ItemJudgment,
    ItemLocation,
    ItemOutcome,
    LimitGroup,
    LossDetails,
    NewClaim,
    Occupancy,
    Opening,
    OpeningKey,
    PolicyNumber,
    Reading,
    Receipt,
    Redaction,
    Region,
    Replacement,
    Review,
    Upload,
    UploadId,
    read_fields,
    review_fields,
)

if TYPE_CHECKING:
    from uuid import UUID

    from claims_handling.application import Claims

ADJUSTER = AdjusterId("adjuster-1")
OTHER_ADJUSTER = AdjusterId("adjuster-2")
NOON = datetime(2026, 5, 4, 12, 0, tzinfo=UTC)


class FixedClock:
    """Implements ``Clock``; a test moves ``moment`` itself."""

    def __init__(self, moment: datetime = NOON) -> None:
        """Stop at ``moment``."""
        self.moment = moment

    def now(self) -> datetime:
        """The moment it stands at."""
        return self.moment


class SequentialIds:
    """Implements ``IdGenerator`` with ids that sort in the order they were made."""

    def __init__(self) -> None:
        """Start at 1."""
        self._last = 0

    def new_id(self) -> UUID:
        """The next id."""
        self._last += 1
        return uuid.UUID(int=self._last)


def open_by_form(
    *,
    caller: AdjusterId = ADJUSTER,
    policy_number: str = "FL12345678",
    date_of_loss: date = date(2026, 4, 30),
    region: str = "FL",
    idempotency_key: str | None = None,
) -> OpenClaimByForm:
    """A command that opens a Claim, each with a key of its own unless given one."""
    return OpenClaimByForm(
        caller=caller,
        caller_name="Dana Reyes",
        idempotency_key=idempotency_key or str(uuid.uuid4()),
        policy_number=policy_number,
        date_of_loss=date_of_loss,
        region=region,
    )


def new_claim(
    *,
    opener: AdjusterId = ADJUSTER,
    opener_name: str = "Dana Reyes",
    opened_at: datetime = NOON,
    idempotency_key: str | None = None,
    policy_number: str = "FL12345678",
) -> NewClaim:
    """A Claim ready to be stored, from a request of its own unless given a key."""
    return NewClaim.by_form(
        claim_id=ClaimId(uuid.uuid7()),
        opening=Opening(
            opener=Adjuster(id=opener, display_name=opener_name),
            opened_at=opened_at,
            key=OpeningKey.derive(
                opener=opener, idempotency_key=idempotency_key or str(uuid.uuid4())
            ),
        ),
        details=LossDetails(
            policy_number=PolicyNumber(value=policy_number),
            date_of_loss=date(2026, 4, 30),
            region=Region(code="FL"),
        ),
        typed_policy_number=f"{policy_number[:2].lower()} {policy_number[2:]}",
    )


def open_by_upload(
    *, caller: AdjusterId = ADJUSTER, idempotency_key: str | None = None
) -> OpenClaimByUpload:
    """A command that opens a Claim for a document still to come."""
    return OpenClaimByUpload(
        caller=caller,
        caller_name="Dana Reyes",
        idempotency_key=idempotency_key or str(uuid.uuid4()),
    )


def new_claim_by_upload(
    *,
    opener: AdjusterId = ADJUSTER,
    opened_at: datetime = NOON,
    idempotency_key: str | None = None,
) -> NewClaim:
    """A Claim ready to be stored that waits for its document."""
    return NewClaim.by_upload(
        claim_id=ClaimId(uuid.uuid7()),
        opening=Opening(
            opener=Adjuster(id=opener, display_name="Dana Reyes"),
            opened_at=opened_at,
            key=OpeningKey.derive(
                opener=opener, idempotency_key=idempotency_key or str(uuid.uuid4())
            ),
        ),
        upload_id=UploadId(uuid.uuid7()),
    )


def upload_of(claim: Claim) -> Upload:
    """The upload a Claim opened by upload waits for."""
    assert claim.current_upload_id is not None
    return Upload(claim_id=claim.id, id=claim.current_upload_id)


def receipt(upload: Upload, *, execution: str = "run-1") -> Receipt:
    """The document of ``upload`` as one pipeline run found it."""
    return Receipt(
        upload=upload,
        version_id="v1",
        etag="e1",
        execution_arn=f"arn:aws:states:us-east-1:000000000000:execution:intake:{execution}",
        received_at=NOON,
    )


def redaction(upload: Upload) -> Redaction:
    """The Redacted Copy of ``upload``."""
    return Redaction(key=upload.redacted_key, counts={"NAME": 2, "ADDRESS": 1})


def extraction(upload: Upload, **raw: str) -> Extraction:
    """Every field of ``upload``: the given ones as read, the others blank."""
    return Extraction(
        upload=upload,
        fields=read_fields(
            {
                FieldKey(key): Reading(raw=text, confidence=Decimal("0.9"))
                for key, text in raw.items()
            }
        ),
        redaction=redaction(upload),
        extracted_at=NOON,
    )


def token(run: str) -> str:
    """What Step Functions hands out for one waiting step of ``run``."""
    return f"task-token-of-{run}"


def failed_extraction(
    upload: Upload, *, failure: ExtractionFailure = ExtractionFailure.NOT_A_PDF
) -> FailedExtraction:
    """``upload`` as something nobody could read."""
    return FailedExtraction(upload=upload, failure=failure, failed_at=NOON)


def accept_all(**corrections: str) -> tuple[FieldDecision, ...]:
    """Every field accepted, but for the ones that get a correction."""
    return tuple(
        FieldDecision(key=key, correction=corrections.get(key.value))
        for key in FieldKey
    )


REVIEWED_VALUES = {
    "policy_number": "TX87654321",
    "policyholder_name": "Marisol Vance",
    "property_state": "TX",
    "date_of_loss": "2026-04-29",
    "net_amount_claimed": "60790.55",
}


def replacement(claim: Claim) -> Replacement:
    """Another document for ``claim``, still to come."""
    return Replacement(
        upload=Upload(claim_id=claim.id, id=UploadId(uuid.uuid7())), at=NOON
    )


def review(
    claim_id: ClaimId,
    *,
    upload_id: UploadId | None,
    at: datetime = NOON,
    is_duplicate_acknowledged: bool = False,
) -> Review:
    """A complete Review whose Adjuster typed the required fields."""
    return Review(
        claim_id=claim_id,
        upload_id=upload_id,
        fields=review_fields((), accept_all(**REVIEWED_VALUES)),
        reviewed_at=at,
        is_duplicate_acknowledged=is_duplicate_acknowledged,
    )


async def reviewed_claim(claims: Claims, **corrections: str) -> Claim:
    """A Claim in ``claims`` whose Review has only the required fields, and these."""
    claim = await claims.open(new_claim_by_upload())
    upload = upload_of(claim)
    await claims.receive(receipt(upload))
    await claims.record(extraction(upload), task_token=token("t"))
    values = REVIEWED_VALUES | corrections
    await claims.finish_review(
        replace(
            review(claim.id, upload_id=upload.id),
            fields=review_fields((), accept_all(**values)),
        )
    )
    return await claims.get(claim.id)


def damaged_item(
    *,
    item_id: UUID | None = None,
    description: str = "Refrigerator",
    location: ItemLocation = ItemLocation.LIVING_AREA,
    replacement_cost_cents: int = 180_000,
    age_years: int | None = 6,
) -> DamagedItem:
    """One Damaged Item, new unless given an id."""
    return DamagedItem(
        id=DamagedItemId(item_id or uuid.uuid4()),
        description=description,
        location=location,
        replacement_cost_cents=replacement_cost_cents,
        age_years=age_years,
        condition_note="Worked well",
    )


def judgment(
    item: DamagedItem,
    *,
    outcome: ItemOutcome = ItemOutcome.COVERED,
    coverage: Coverage | None = Coverage.BUILDING,
    item_class: ItemClass | None = ItemClass.STRUCTURE,
    limit_group: LimitGroup = LimitGroup.NONE,
) -> ItemJudgment:
    """The agent's judgment of ``item``."""
    return ItemJudgment(
        item_id=item.id,
        outcome=outcome,
        coverage=coverage,
        item_class=item_class,
        limit_group=limit_group,
        reason="It is part of the dwelling.",
        clauses=(ClauseId("III.A.1"),),
    )


class FactChanges(TypedDict, total=False):
    """Settlement Facts to change in ``claim_facts``."""

    full_replacement_cost_cents: int | None
    building_type: BuildingType | None
    occupancy: Occupancy | None
    coverage_a_limit_cents: int | None
    coverage_a_deductible_cents: int | None
    coverage_b_limit_cents: int | None
    coverage_b_deductible_cents: int | None


def claim_facts(**changes: Unpack[FactChanges]) -> ClaimFacts:
    """What is known of a home that is paid at replacement cost, but for ``changes``."""
    insured_home = replace(
        BLANK_FACTS,
        full_replacement_cost_cents=30_000_000,
        building_type=BuildingType.SINGLE_FAMILY,
        occupancy=Occupancy.PRINCIPAL_RESIDENCE,
        coverage_a_limit_cents=25_000_000,
        coverage_a_deductible_cents=200_000,
        coverage_b_limit_cents=10_000_000,
        coverage_b_deductible_cents=100_000,
    )
    return ClaimFacts.of(replace(insured_home, **changes), reviewed=())

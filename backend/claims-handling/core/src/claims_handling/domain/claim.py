"""Claim: a request for payment for one flood loss, and how it is opened."""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, NewType, Self
from uuid import UUID

from claims_handling.domain.field_definition import FieldKey

if TYPE_CHECKING:
    from datetime import date, datetime
    from decimal import Decimal

    from claims_handling.domain.adjuster import AdjusterId
    from claims_handling.domain.claim_number import ClaimNumber
    from claims_handling.domain.extracted_field import Box
    from claims_handling.domain.likely_duplicate import LikelyDuplicate
    from claims_handling.domain.opening import Opening
    from claims_handling.domain.policy_number import PolicyNumber
    from claims_handling.domain.region import Region

ClaimId = NewType("ClaimId", UUID)
UploadId = NewType("UploadId", UUID)


class ClaimState(StrEnum):
    """Where a Claim is in its Claim Lifecycle, as far as this context goes yet."""

    OPENED = "opened"
    EXTRACTING = "extracting"
    AWAITING_REVIEW = "awaiting_review"
    REVIEWED = "reviewed"


class OpenedVia(StrEnum):
    """How the Adjuster opened the Claim."""

    FORM = "form"
    UPLOAD = "upload"


class ExtractionFailure(StrEnum):
    """Why a Claim has no fields, as far as its Adjuster can do something about it."""

    NOT_A_PDF = "not_a_pdf"
    TOO_MANY_PAGES = "too_many_pages"
    NOT_A_PROOF_OF_LOSS = "not_a_proof_of_loss"
    # Ours to look into; the document may be fine.
    FAILED = "failed"


class FieldOrigin(StrEnum):
    """Where a field's value comes from."""

    EXTRACTION = "extraction"
    FORM = "form"


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldValue:
    """A field as the Claim holds it: read from its document, or typed.

    Typed values have no confidence and no place on a page.
    """

    key: FieldKey
    origin: FieldOrigin
    raw: str | None
    normalised: str | None
    confidence: Decimal | None = None
    boxes: tuple[Box, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class EnteredValue:
    """A field an Adjuster typed: their words, and the canonical text for them."""

    key: FieldKey
    raw: str
    normalised: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LossDetails:
    """What opening by form asks for: whose policy, when, and where."""

    policy_number: PolicyNumber
    date_of_loss: date
    region: Region


@dataclass(frozen=True, slots=True, kw_only=True)
class NewClaim:
    """A Claim about to be opened. Storing it is what gives it a Claim Number."""

    id: ClaimId
    opening: Opening
    opened_via: OpenedVia
    policy_number: PolicyNumber | None
    date_of_loss: date | None
    entered: tuple[EnteredValue, ...]
    # The upload its Proof of Loss is expected as; None when opened by hand.
    upload_id: UploadId | None

    @classmethod
    def by_form(
        cls,
        *,
        claim_id: ClaimId,
        opening: Opening,
        details: LossDetails,
        typed_policy_number: str,
    ) -> Self:
        """Open from typed details, which later stand next to the document's."""
        day = details.date_of_loss.isoformat()
        region = details.region.code
        return cls(
            id=claim_id,
            opening=opening,
            opened_via=OpenedVia.FORM,
            policy_number=details.policy_number,
            date_of_loss=details.date_of_loss,
            upload_id=None,
            entered=(
                EnteredValue(
                    key=FieldKey.POLICY_NUMBER,
                    raw=typed_policy_number,
                    normalised=details.policy_number.value,
                ),
                EnteredValue(key=FieldKey.DATE_OF_LOSS, raw=day, normalised=day),
                EnteredValue(
                    key=FieldKey.PROPERTY_STATE, raw=region, normalised=region
                ),
            ),
        )

    @classmethod
    def by_upload(
        cls, *, claim_id: ClaimId, opening: Opening, upload_id: UploadId
    ) -> Self:
        """Open from a document still to come, which will say everything else."""
        return cls(
            id=claim_id,
            opening=opening,
            opened_via=OpenedVia.UPLOAD,
            policy_number=None,
            date_of_loss=None,
            entered=(),
            upload_id=upload_id,
        )

    def numbered(self, number: ClaimNumber) -> Claim:
        """The Claim this becomes once it holds ``number``.

        Only whoever stores it can tell whether it has a Likely Duplicate.
        """
        return Claim(
            id=self.id,
            number=number,
            state=ClaimState.OPENED,
            opened_via=self.opened_via,
            assignee=self.opening.opener.id,
            opened_at=self.opening.opened_at,
            policyholder_name=None,
            current_upload_id=self.upload_id,
            document_version=None,
            extraction_failure=None,
            has_redaction_failed=False,
            likely_duplicate=None,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Claim:
    """A Claim as the worklist shows it."""

    id: ClaimId
    number: ClaimNumber
    state: ClaimState
    opened_via: OpenedVia
    assignee: AdjusterId
    opened_at: datetime
    # As reviewed, else as read from the current Proof of Loss; None before that.
    policyholder_name: str | None
    # The upload that counts now, whether its document arrived yet or not.
    current_upload_id: UploadId | None
    # The stored version of its document that arrived first; None before that.
    document_version: str | None
    # What kept the current upload from being read.
    extraction_failure: ExtractionFailure | None
    # Whether the current upload was read, but has no Redacted Copy.
    has_redaction_failed: bool
    # The other Claim this one points at, to be checked before the Review ends.
    likely_duplicate: LikelyDuplicate | None

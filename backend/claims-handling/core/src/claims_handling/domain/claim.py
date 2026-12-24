"""Claim: a request for payment for one flood loss, and how it is opened."""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, NewType, Self
from uuid import UUID

if TYPE_CHECKING:
    from datetime import date, datetime

    from claims_handling.domain.adjuster import AdjusterId
    from claims_handling.domain.claim_number import ClaimNumber
    from claims_handling.domain.opening import Opening
    from claims_handling.domain.policy_number import PolicyNumber
    from claims_handling.domain.region import Region

ClaimId = NewType("ClaimId", UUID)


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


class FieldKey(StrEnum):
    """The fields of a Claim, by the name they are stored and sent under."""

    POLICY_NUMBER = "policy_number"
    DATE_OF_LOSS = "date_of_loss"
    PROPERTY_STATE = "property_state"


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

    def numbered(self, number: ClaimNumber) -> Claim:
        """The Claim this becomes once it holds ``number``."""
        return Claim(
            id=self.id,
            number=number,
            state=ClaimState.OPENED,
            opened_via=self.opened_via,
            assignee=self.opening.opener.id,
            opened_at=self.opening.opened_at,
            policyholder_name=None,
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
    # Read from the current Proof of Loss, so None until one was extracted.
    policyholder_name: str | None

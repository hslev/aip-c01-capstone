"""Valid Claims Handling objects, with any part overridable."""

import uuid
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from claims_handling.application import OpenClaimByForm
from claims_handling.domain import (
    Adjuster,
    AdjusterId,
    ClaimId,
    LossDetails,
    NewClaim,
    Opening,
    OpeningKey,
    PolicyNumber,
    Region,
)

if TYPE_CHECKING:
    from uuid import UUID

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
    claim_id: UUID | None = None,
    opener: AdjusterId = ADJUSTER,
    opened_at: datetime = NOON,
    idempotency_key: str | None = None,
) -> NewClaim:
    """A Claim ready to be stored, from a request of its own unless given a key."""
    return NewClaim.by_form(
        claim_id=ClaimId(claim_id or uuid.uuid7()),
        opening=Opening(
            opener=Adjuster(id=opener, display_name="Dana Reyes"),
            opened_at=opened_at,
            key=OpeningKey.derive(
                opener=opener, idempotency_key=idempotency_key or str(uuid.uuid4())
            ),
        ),
        details=LossDetails(
            policy_number=PolicyNumber(value="FL12345678"),
            date_of_loss=date(2026, 4, 30),
            region=Region(code="FL"),
        ),
        typed_policy_number="fl 12345678",
    )

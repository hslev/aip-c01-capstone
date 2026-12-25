"""Opening: who opens a Claim, when, and on which request."""

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.domain.adjuster import Adjuster, AdjusterId


@dataclass(frozen=True, slots=True, kw_only=True)
class OpeningKey:
    """Marks the one request that may open a Claim, however often it arrives.

    Stored with the Claim, so it is a hash: a caller's own key may hold anything.
    """

    value: str

    @classmethod
    def derive(cls, *, opener: AdjusterId, idempotency_key: str) -> Self:
        """Include the opener: two Adjusters sending one key are two requests."""
        # As JSON, so that no other pair of texts can run together into the same one.
        request = json.dumps([opener, idempotency_key])
        return cls(value=hashlib.sha256(request.encode()).hexdigest())


@dataclass(frozen=True, slots=True, kw_only=True)
class Opening:
    """The same for every way of opening a Claim."""

    opener: Adjuster
    opened_at: datetime
    key: OpeningKey

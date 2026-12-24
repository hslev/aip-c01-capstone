"""The ``Claims`` port in memory, for tests of use cases and of entrypoints.

It lives here, not among the tests, because every deployable's tests need it. One
contract suite holds it to the same behaviour as the Postgres adapter.
"""

from dataclasses import replace
from typing import TYPE_CHECKING

from claims_handling.application import (
    ClaimAlreadyOpenedError,
    ClaimNotFoundError,
    ClaimsUnavailableError,
)
from claims_handling.domain import (
    FORM_ORDER,
    ClaimNumber,
    ClaimState,
    FieldKey,
    FieldOrigin,
    FieldValue,
)

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.domain import (
        AdjusterId,
        Claim,
        ClaimId,
        Extraction,
        NewClaim,
        OpeningKey,
        Receipt,
        UploadId,
    )


class InMemoryClaims:
    """Implements ``Claims``, with the two ways a database fails its caller.

    ``unavailable`` makes every call fail with it. ``lose_next_answer`` stores the
    next Claim but fails all the same, as when a commit's answer never arrives.
    """

    def __init__(self, *, unavailable: Exception | None = None) -> None:
        """Start without Claims."""
        self.unavailable = unavailable
        self.lose_next_answer = False
        self._claims: dict[ClaimId, Claim] = {}
        self._opened_by: dict[OpeningKey, ClaimId] = {}
        self._last_number: dict[int, int] = {}
        self._entered: dict[ClaimId, tuple[FieldValue, ...]] = {}
        self._extracted: dict[UploadId, tuple[FieldValue, ...]] = {}
        self._received_by: dict[UploadId, str] = {}

    async def open(self, new_claim: NewClaim) -> Claim:
        """Store the Claim under the next number of its year."""
        self._check_available()
        key = new_claim.opening.key
        if key in self._opened_by:
            return self._claims[self._opened_by[key]]
        if new_claim.id in self._claims:
            raise ClaimAlreadyOpenedError(claim_id=new_claim.id)
        year = new_claim.opening.opened_at.year
        sequence = self._last_number.get(year, 0) + 1
        claim = new_claim.numbered(ClaimNumber(year=year, sequence=sequence))
        self._last_number[year] = sequence
        self._claims[claim.id] = claim
        self._opened_by[key] = claim.id
        self._entered[claim.id] = tuple(
            FieldValue(
                key=entered.key,
                origin=FieldOrigin.FORM,
                raw=entered.raw,
                normalised=entered.normalised,
            )
            for entered in sorted(new_claim.entered, key=lambda e: FORM_ORDER[e.key])
        )
        if self.lose_next_answer:
            self.lose_next_answer = False
            raise ClaimsUnavailableError(dependency="memory")
        return claim

    async def get(self, claim_id: ClaimId) -> Claim:
        """The Claim, whoever it is assigned to."""
        self._check_available()
        try:
            return self._claims[claim_id]
        except KeyError:
            raise ClaimNotFoundError(claim_id=claim_id) from None

    async def assigned_to(
        self, adjuster: AdjusterId, *, before: ClaimId | None, limit: int
    ) -> tuple[Claim, ...]:
        """An Adjuster's Claims by descending id."""
        self._check_available()
        theirs = [
            claim
            for claim in self._claims.values()
            if claim.assignee == adjuster and (before is None or claim.id < before)
        ]
        return tuple(sorted(theirs, key=lambda c: c.id, reverse=True)[:limit])

    async def field_values(self, claim_id: ClaimId) -> tuple[FieldValue, ...]:
        """The current upload's values, then the typed ones."""
        self._check_available()
        claim = self._claims.get(claim_id)
        if claim is None:
            return ()
        extracted = (
            ()
            if claim.current_upload_id is None
            else self._extracted.get(claim.current_upload_id, ())
        )
        return extracted + self._entered[claim_id]

    async def receive(self, receipt: Receipt) -> bool:
        """Opened becomes Extracting for the first run that asks."""
        self._check_available()
        upload = receipt.upload
        claim = self._claims.get(upload.claim_id)
        if claim is None or claim.current_upload_id != upload.id:
            return False
        if upload.id not in self._received_by and claim.state is ClaimState.OPENED:
            self._received_by[upload.id] = receipt.execution_arn
            self._claims[claim.id] = replace(claim, state=ClaimState.EXTRACTING)
        return self._received_by.get(upload.id) == receipt.execution_arn

    async def record(self, extraction: Extraction) -> bool:
        """Extracting becomes Awaiting Review, once."""
        self._check_available()
        upload = extraction.upload
        claim = self._claims.get(upload.claim_id)
        if (
            claim is None
            or claim.current_upload_id != upload.id
            or claim.state is not ClaimState.EXTRACTING
        ):
            return False
        values = tuple(
            FieldValue(
                key=field.key,
                origin=FieldOrigin.EXTRACTION,
                raw=field.raw,
                normalised=field.normalised,
                confidence=field.confidence,
                boxes=field.boxes,
            )
            for field in extraction.fields
        )
        self._extracted[upload.id] = values
        names = {value.key: value.normalised for value in values}
        self._claims[claim.id] = replace(
            claim,
            state=ClaimState.AWAITING_REVIEW,
            policyholder_name=names.get(FieldKey.POLICYHOLDER_NAME),
        )
        return True

    async def opened_before(
        self, moment: datetime, *, adjuster: AdjusterId
    ) -> tuple[ClaimId, ...]:
        """Their ids, oldest first."""
        self._check_available()
        return tuple(
            sorted(
                claim.id
                for claim in self._claims.values()
                if claim.assignee == adjuster and claim.opened_at < moment
            )
        )

    async def remove(
        self, claim_id: ClaimId, *, adjuster: AdjusterId, opened_before: datetime
    ) -> bool:
        """Forget the Claim; its opening key may be used again."""
        self._check_available()
        claim = self._claims.get(claim_id)
        if (
            claim is None
            or claim.assignee != adjuster
            or claim.opened_at >= opened_before
        ):
            return False
        del self._claims[claim_id]
        self._opened_by = {
            key: opened for key, opened in self._opened_by.items() if opened != claim_id
        }
        return True

    def _check_available(self) -> None:
        if self.unavailable is not None:
            raise self.unavailable

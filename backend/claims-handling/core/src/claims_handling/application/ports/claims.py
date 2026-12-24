"""The store of Claims, with everything known of them."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, override

from claims_handling.domain import Conflict, NotFound, Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.domain import (
        AdjusterId,
        Claim,
        ClaimId,
        Extraction,
        FailedExtraction,
        FieldValue,
        NewClaim,
        Receipt,
        Replacement,
        Review,
        ReviewedField,
    )


@dataclass(kw_only=True)
class ClaimNotFoundError(NotFound):
    """No such Claim, or it isn't the caller's: the two look the same on purpose."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"no Claim {self.claim_id}"


@dataclass(kw_only=True)
class ClaimAlreadyOpenedError(Conflict):
    """A Claim with this id is already stored."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"Claim {self.claim_id} is already open"


@dataclass(kw_only=True)
class ClaimsUnavailableError(Unavailable):
    """The Claims can't be reached now, for example while the database wakes up."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ClaimsStoreFailedError(UpstreamFailed):
    """The store refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitedRun:
    """The pipeline run that waited for a Review, if there was one."""

    # Lets its holder end the run, so it is never logged or shown.
    task_token: str | None = field(repr=False)
    waiting_since: datetime | None


class Claims(Protocol):
    """Every stored Claim.

    Each method may also raise ``ClaimsUnavailableError`` (try again in seconds;
    whether a write happened is unknown) or ``ClaimsStoreFailedError``.
    """

    async def open(self, new_claim: NewClaim) -> Claim:
        """Store the Claim, its opener and what they entered, all or nothing.

        Takes the next Claim Number of the UTC year it was opened in. Numbers have
        no gaps: a failed open gives its number back.

        Points it at its Likely Duplicate: the Claim opened first of those with the
        same policy number and date of loss. That one never points back, also when it
        is looked at again later: a Claim that points here is left out.

        One Claim per opening key: when a Claim already has it, that Claim is
        returned as it is now and no number is taken, also when two opens race.
        So after ``ClaimsUnavailableError`` it is safe to open again.

        Raises:
            ClaimAlreadyOpenedError: another opening key opened a Claim with this id.
        """
        ...

    async def get(self, claim_id: ClaimId) -> Claim:
        """The Claim, whoever it is assigned to: the caller checks that.

        Raises:
            ClaimNotFoundError: there is none.
        """
        ...

    async def assigned_to(
        self, adjuster: AdjusterId, *, before: ClaimId | None, limit: int
    ) -> tuple[Claim, ...]:
        """Up to ``limit`` of an Adjuster's Claims, newest first, after ``before``."""
        ...

    async def field_values(self, claim_id: ClaimId) -> tuple[FieldValue, ...]:
        """What is known of a Claim's fields; nothing for a Claim that isn't there.

        The values read from the current upload, then those typed in the form, each
        in the order of the form.
        """
        ...

    async def receive(self, receipt: Receipt) -> bool:
        """Take the document in for one pipeline run: Opened becomes Extracting.

        True when the upload is the Claim's current one and this run is the one that
        received it, also when it is told so again. False when another run did, or
        when the upload no longer counts: the run has nothing to do then.
        """
        ...

    async def record(
        self, outcome: Extraction | FailedExtraction, *, task_token: str
    ) -> bool:
        """Move Extracting to Awaiting Review with what was read, all or nothing.

        Stores every field, or why there are none, and the token that ends the run
        which now waits for the Review. Fills the Claim's own policy number and date
        of loss where they are blank; what an Adjuster typed stays. Looks for a Likely
        Duplicate again, by what was typed and by what was read.

        Without a Redacted Copy the Claim says that redacting failed; the fields are
        stored all the same.

        Safe to record again: a Claim that awaits the Review of this upload already
        keeps its fields and takes the new token, because each try has its own.

        False, and nothing stored, when the upload is no longer current or its Review
        is over: nobody will ever use the token.
        """
        ...

    async def replace_upload(self, replacement: Replacement) -> tuple[AwaitedRun, ...]:
        """Expect another document, all or nothing: the Claim is Opened until it comes.

        Whatever upload counted before is superseded. It is kept with its fields,
        but nothing of it shows on the Claim any more, its Likely Duplicate included.

        Returns the runs that still wait for a Review of a superseded document. Each
        comes back at every replacement until ``forget_task_token``.

        Raises:
            NotAcceptingUploadsError: the Claim is neither in Opened nor in Awaiting
                Review.
        """
        ...

    async def finish_review(self, review: Review) -> AwaitedRun:
        """Store every decision and move Awaiting Review to Reviewed, all or nothing.

        The reviewed policy number and date of loss become the Claim's own. Returns
        the run to tell; its token stays stored until ``forget_task_token``.

        Raises:
            NotAwaitingReviewError: the Claim isn't in Awaiting Review with that
                upload. Of two Reviews at once, one gets this.
        """
        ...

    async def forget_task_token(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Drop a token that was used. Safe to repeat."""
        ...

    async def reviewed_fields(self, claim_id: ClaimId) -> tuple[ReviewedField, ...]:
        """The decisions of a Claim's Review in the order of the form, if it had one."""
        ...

    async def opened_before(
        self, moment: datetime, *, adjuster: AdjusterId
    ) -> tuple[ClaimId, ...]:
        """All of an Adjuster's Claims opened strictly before ``moment``."""
        ...

    async def unfinished_runs(self, claim_id: ClaimId) -> tuple[str, ...]:
        """The pipeline runs that still work for the Claim.

        The one that reads its document, and those that wait for a Review of any of
        its documents.
        """
        ...

    async def remove(
        self, claim_id: ClaimId, *, adjuster: AdjusterId, opened_before: datetime
    ) -> bool:
        """Delete a Claim with its documents and fields, for good.

        Only if it is that Adjuster's and was opened strictly before the moment.
        False, and nothing deleted, otherwise. Its Claim Number isn't used again.
        """
        ...

"""An Adjuster submits their Review, which ends the pipeline run that waited for it."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from claims_handling.application.end_run import end_run
from claims_handling.application.get_claim import ClaimRequest, GetClaim
from claims_handling.domain import (
    ClaimState,
    FieldKey,
    NotAwaitingReviewError,
    Review,
    UnacknowledgedDuplicateError,
    review_fields,
)

if TYPE_CHECKING:
    from claims_handling.application.ports import (
        Claims,
        Clock,
        IngestMetrics,
        ReviewSignals,
    )
    from claims_handling.domain import (
        AdjusterId,
        Claim,
        ClaimId,
        ClaimsHandlingError,
        FieldDecision,
        UploadId,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewSubmission:
    """Command: one decision per field, for one Claim."""

    caller: AdjusterId
    claim_id: ClaimId
    decisions: tuple[FieldDecision, ...]
    # The upload whose fields the Adjuster saw. None takes the current one.
    upload_id: UploadId | None = None
    # Whether they say they checked the Likely Duplicate, if there is one.
    is_duplicate_acknowledged: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmittedReview:
    """The Reviewed Claim, and what kept its pipeline run from hearing of it."""

    claim: Claim
    # None when the run was told, or none was waiting.
    signal_failure: ClaimsHandlingError | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmitReview:
    """Store the Review first, then tell the waiting run.

    In that order, because the Review is the Adjuster's work and the run only waits
    for it. A signal that fails is counted and reported, and undoes nothing.
    """

    claims: Claims
    signals: ReviewSignals
    metrics: IngestMetrics
    clock: Clock

    async def __call__(self, cmd: ReviewSubmission) -> SubmittedReview:
        """Move the caller's Claim from Awaiting Review to Reviewed.

        Raises:
            ClaimNotFoundError: there is none, or it is another Adjuster's.
            NotAwaitingReviewError: it isn't in Awaiting Review, somebody submitted at
                the same moment, or another document came since the Adjuster looked.
            IncompleteReviewError: names every field that still needs attention.
            UnacknowledgedDuplicateError: nobody said the Likely Duplicate was checked.
        """
        claim = await GetClaim(claims=self.claims)(
            ClaimRequest(caller=cmd.caller, claim_id=cmd.claim_id)
        )
        is_replaced = cmd.upload_id not in {None, claim.current_upload_id}
        if claim.state is not ClaimState.AWAITING_REVIEW or is_replaced:
            raise NotAwaitingReviewError(claim_id=claim.id)
        fields = review_fields(await self.claims.field_values(claim.id), cmd.decisions)
        duplicate = await self.claims.likely_duplicate(claim.id)
        if duplicate is not None and not cmd.is_duplicate_acknowledged:
            raise UnacknowledgedDuplicateError(claim_id=claim.id)
        review = Review(
            claim_id=claim.id,
            upload_id=claim.current_upload_id,
            fields=fields,
            reviewed_at=self.clock.now(),
            is_duplicate_acknowledged=duplicate is not None,
        )
        run = await self.claims.finish_review(review)
        if run.waiting_since is not None:
            self.metrics.review_waited(review.reviewed_at - run.waiting_since)
        return SubmittedReview(
            claim=replace(
                claim,
                state=ClaimState.REVIEWED,
                policyholder_name=review.value_of(FieldKey.POLICYHOLDER_NAME),
            ),
            signal_failure=await self._signal(claim.id, run.task_token),
        )

    async def _signal(
        self, claim_id: ClaimId, task_token: str | None
    ) -> ClaimsHandlingError | None:
        if task_token is None:
            return None
        return await end_run(
            self.signals.reviewed(claim_id, task_token=task_token),
            claims=self.claims,
            metrics=self.metrics,
            claim_id=claim_id,
            task_token=task_token,
        )

"""An Adjuster attaches a Proof of Loss to a Claim, or replaces the one it has."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.application.end_run import RunEnder
from claims_handling.application.get_claim import ClaimRequest, GetClaim
from claims_handling.domain import (
    Replacement,
    Upload,
    UploadId,
)

if TYPE_CHECKING:
    from claims_handling.application.ports import (
        Claims,
        Clock,
        IdGenerator,
        IngestMetrics,
        ReviewSignals,
    )
    from claims_handling.domain import ClaimsHandlingError


@dataclass(frozen=True, slots=True, kw_only=True)
class AttachedProofOfLoss:
    """The upload the Claim waits for, and what kept old runs from hearing of it."""

    upload: Upload
    signal_failures: tuple[ClaimsHandlingError, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class AttachProofOfLoss:
    """Supersede the current upload first, then end the run that waited for it.

    In that order, as in ``SubmitReview``. A run that can't be told now is told at the
    next replacement; meanwhile it holds nothing up.
    """

    claims: Claims
    signals: ReviewSignals
    metrics: IngestMetrics
    clock: Clock
    ids: IdGenerator

    async def __call__(self, cmd: ClaimRequest) -> AttachedProofOfLoss:
        """Return a new upload; the Claim is in Opened until its document arrives.

        Raises:
            ClaimNotFoundError: there is none, or it is another Adjuster's.
            NotAcceptingUploadsError: its document is being read, or was reviewed.
        """
        claim = await GetClaim(claims=self.claims)(cmd)
        upload = Upload(claim_id=claim.id, id=UploadId(self.ids.new_id()))
        runs = await self.claims.replace_upload(
            Replacement(upload=upload, at=self.clock.now())
        )
        ender = RunEnder(claims=self.claims, signals=self.signals, metrics=self.metrics)
        failures = [
            await ender.superseded(claim.id, task_token=run.task_token)
            for run in runs
            if run.task_token is not None
        ]
        return AttachedProofOfLoss(
            upload=upload,
            signal_failures=tuple(error for error in failures if error is not None),
        )

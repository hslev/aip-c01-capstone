"""Telling a pipeline run that its wait for a Review is over."""

import contextlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.domain import Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from claims_handling.application.ports import Claims, IngestMetrics, ReviewSignals
    from claims_handling.domain import ClaimId, ClaimsHandlingError


@dataclass(frozen=True, slots=True, kw_only=True)
class RunEnder:
    """Signals the run that holds a task token, then forgets the token.

    What the Adjuster asked for is stored by then, so a signal that fails is counted
    and returned, never raised. Its token stays, to show which run still waits.
    """

    claims: Claims
    signals: ReviewSignals
    metrics: IngestMetrics

    async def reviewed(
        self, claim_id: ClaimId, *, task_token: str
    ) -> ClaimsHandlingError | None:
        """The Review it waited for was submitted."""
        return await self._end(
            self.signals.reviewed(claim_id, task_token=task_token),
            claim_id=claim_id,
            task_token=task_token,
        )

    async def superseded(
        self, claim_id: ClaimId, *, task_token: str
    ) -> ClaimsHandlingError | None:
        """Another document took the place of the one it read."""
        error = await self._end(
            self.signals.superseded(claim_id, task_token=task_token),
            claim_id=claim_id,
            task_token=task_token,
        )
        if error is None:
            self.metrics.run_superseded()
        elif isinstance(error, UpstreamFailed):
            # Refused for good. Kept, it would be sent again at every replacement.
            await self._forget(claim_id, task_token)
        return error

    async def _end(
        self, signal: Awaitable[None], *, claim_id: ClaimId, task_token: str
    ) -> ClaimsHandlingError | None:
        try:
            await signal
        except (Unavailable, UpstreamFailed) as error:
            self.metrics.review_signal_failed()
            return error
        await self._forget(claim_id, task_token)
        return None

    async def _forget(self, claim_id: ClaimId, task_token: str) -> None:
        # A used token opens nothing, so the Adjuster needn't hear of one that stays.
        with contextlib.suppress(Unavailable, UpstreamFailed):
            await self.claims.forget_task_token(claim_id, task_token=task_token)

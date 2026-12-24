"""Telling a pipeline run that its wait for a Review is over."""

from typing import TYPE_CHECKING

from claims_handling.domain import Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from claims_handling.application.ports import Claims, IngestMetrics
    from claims_handling.domain import ClaimId, ClaimsHandlingError


async def end_run(
    signal: Awaitable[None],
    *,
    claims: Claims,
    metrics: IngestMetrics,
    claim_id: ClaimId,
    task_token: str,
) -> ClaimsHandlingError | None:
    """Send ``signal``, then forget the token it used.

    What the Adjuster asked for is stored by then, so a signal that fails is counted
    and returned, never raised. Its token stays, to show which run still waits.
    """
    try:
        await signal
    except (Unavailable, UpstreamFailed) as error:
        metrics.review_signal_failed()
        return error
    try:
        await claims.forget_task_token(claim_id, task_token=task_token)
    except Unavailable, UpstreamFailed:
        # A used token opens nothing, so the Adjuster needn't hear of it.
        return None
    return None

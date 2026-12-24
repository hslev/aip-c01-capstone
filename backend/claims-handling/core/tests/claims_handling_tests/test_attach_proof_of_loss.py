"""Attaching a Proof of Loss, and replacing one that came before."""

from typing import TYPE_CHECKING

import pytest

from claims_handling.adapters import (
    InMemoryClaims,
    InMemoryMetrics,
    InMemoryReviewSignals,
)
from claims_handling.application import (
    AttachProofOfLoss,
    ClaimNotFoundError,
    ClaimRequest,
    ReviewSignalFailedError,
    ReviewSignalUnavailableError,
)
from claims_handling.domain import ClaimState, NotAcceptingUploadsError, Upload

from .builders import (
    ADJUSTER,
    OTHER_ADJUSTER,
    FixedClock,
    SequentialIds,
    extraction,
    new_claim,
    new_claim_by_upload,
    receipt,
    token,
    upload_of,
)

if TYPE_CHECKING:
    from claims_handling.domain import AdjusterId, Claim


class _System:
    """Everything a new Proof of Loss touches, in memory."""

    def __init__(self) -> None:
        self.claims = InMemoryClaims()
        self.signals = InMemoryReviewSignals()
        self.metrics = InMemoryMetrics()
        self.attach = AttachProofOfLoss(
            claims=self.claims,
            signals=self.signals,
            metrics=self.metrics,
            clock=FixedClock(),
            ids=SequentialIds(),
        )

    async def awaiting_review(self) -> Claim:
        """A Claim whose run waits for its Review."""
        claim = await self.claims.open(new_claim_by_upload())
        upload = upload_of(claim)
        await self.claims.receive(receipt(upload))
        await self.claims.record(extraction(upload), task_token=token("t"))
        return claim


@pytest.fixture
def system() -> _System:
    """Nothing in it yet."""
    return _System()


def _by(claim: Claim, caller: AdjusterId = ADJUSTER) -> ClaimRequest:
    return ClaimRequest(caller=caller, claim_id=claim.id)


async def test_a_claim_opened_by_form_gets_a_document_to_wait_for(
    system: _System,
) -> None:
    """No run waited, so there is nobody to tell."""
    claim = await system.claims.open(new_claim())

    attached = await system.attach(_by(claim))

    assert attached.signal_failures == ()
    waiting = await system.claims.get(claim.id)
    assert upload_of(waiting) == attached.upload
    assert (system.signals.superseded_runs, system.metrics.superseded_runs) == ([], 0)


async def test_a_replaced_documents_run_ends(system: _System) -> None:
    """It would wait for 90 days for a Review that can't come."""
    claim = await system.awaiting_review()

    attached = await system.attach(_by(claim))

    assert attached.upload != Upload(claim_id=claim.id, id=upload_of(claim).id)
    assert (await system.claims.get(claim.id)).state is ClaimState.OPENED
    assert system.signals.superseded_runs == [(claim.id, token("t"))]
    assert system.signals.sent == []
    assert system.metrics.superseded_runs == 1
    assert not system.claims.waits_for_signal(claim.id)


async def test_a_run_that_cannot_be_told_now_is_told_next_time(
    system: _System,
) -> None:
    """The Adjuster gets their upload either way."""
    claim = await system.awaiting_review()
    outage = ReviewSignalUnavailableError(dependency="memory")
    system.signals.failure = outage

    first = await system.attach(_by(claim))
    system.signals.failure = None
    second = await system.attach(_by(claim))

    assert first.signal_failures == (outage,)
    assert second.signal_failures == ()
    assert (system.metrics.failed_signals, system.metrics.superseded_runs) == (1, 1)
    assert system.signals.superseded_runs == [(claim.id, token("t"))]


async def test_a_run_that_is_gone_is_told_once(system: _System) -> None:
    """Every later replacement would raise the same alarm again."""
    claim = await system.awaiting_review()
    system.signals.failure = ReviewSignalFailedError(dependency="memory")

    first = await system.attach(_by(claim))
    second = await system.attach(_by(claim))

    assert len(first.signal_failures) == 1
    assert second.signal_failures == ()
    assert system.metrics.failed_signals == 1


async def test_a_document_that_is_being_read_stays(system: _System) -> None:
    """The error the port promises comes through."""
    claim = await system.claims.open(new_claim_by_upload())
    await system.claims.receive(receipt(upload_of(claim)))

    with pytest.raises(NotAcceptingUploadsError, match=str(claim.id)):
        await system.attach(_by(claim))


async def test_another_adjusters_claim_takes_no_document(system: _System) -> None:
    """The same answer as for an id nobody has, and nothing is replaced."""
    claim = await system.awaiting_review()

    with pytest.raises(ClaimNotFoundError):
        await system.attach(_by(claim, OTHER_ADJUSTER))

    assert (await system.claims.get(claim.id)).state is ClaimState.AWAITING_REVIEW

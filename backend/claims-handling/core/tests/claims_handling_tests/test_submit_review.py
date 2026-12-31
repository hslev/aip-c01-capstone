"""Submitting a Review, and what the Claim says before and after."""

from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from claims_handling.adapters import (
    InMemoryClaims,
    InMemoryDocumentLinks,
    InMemoryMetrics,
    InMemoryReviewSignals,
)
from claims_handling.application import (
    ClaimNotFoundError,
    ClaimRequest,
    GetClaimDetail,
    ReviewSignalFailedError,
    ReviewSubmission,
    SubmitReview,
)
from claims_handling.domain import (
    ClaimState,
    CrossCheck,
    ExtractionFailure,
    FieldKey,
    IncompleteReviewError,
    NotAwaitingReviewError,
    UnacknowledgedDuplicateError,
    ValueOrigin,
)

from .builders import (
    ADJUSTER,
    NOON,
    OTHER_ADJUSTER,
    REVIEWED_VALUES,
    FixedClock,
    accept_all,
    extraction,
    failed_extraction,
    new_claim,
    new_claim_by_upload,
    receipt,
    replacement,
    token,
    upload_of,
)

if TYPE_CHECKING:
    from claims_handling.application import ClaimDetail
    from claims_handling.domain import AdjusterId, Claim, Extraction, FailedExtraction

LATER = NOON + timedelta(minutes=20)


class _System:
    """Everything one Adjuster's Review touches, in memory."""

    def __init__(self) -> None:
        self.claims = InMemoryClaims()
        self.signals = InMemoryReviewSignals()
        self.metrics = InMemoryMetrics()
        self.clock = FixedClock(LATER)

    async def awaiting_review(
        self, outcome: ExtractionFailure | None = None, **raw: str
    ) -> Claim:
        """A Claim whose document says ``raw``, or failed with ``outcome``."""
        claim = await self.claims.open(new_claim_by_upload())
        upload = upload_of(claim)
        await self.claims.receive(receipt(upload))
        recorded: Extraction | FailedExtraction = (
            extraction(upload, **raw)
            if outcome is None
            else failed_extraction(upload, failure=outcome)
        )
        await self.claims.record(recorded, task_token=token("t"))
        return claim

    @property
    def submit(self) -> SubmitReview:
        """The use case under test."""
        return SubmitReview(
            claims=self.claims,
            signals=self.signals,
            metrics=self.metrics,
            clock=self.clock,
        )

    async def detail(self, claim: Claim) -> ClaimDetail:
        """What the Adjuster's screen shows."""
        return await GetClaimDetail(
            claims=self.claims, links=InMemoryDocumentLinks(), clock=self.clock
        )(ClaimRequest(caller=ADJUSTER, claim_id=claim.id))


@pytest.fixture
def system() -> _System:
    """Nothing in it yet."""
    return _System()


def _submission(
    claim: Claim, *, caller: AdjusterId = ADJUSTER, **corrections: str
) -> ReviewSubmission:
    return ReviewSubmission(
        caller=caller,
        claim_id=claim.id,
        decisions=accept_all(**{**REVIEWED_VALUES, **corrections}),
    )


async def test_a_submitted_review_moves_the_claim_on_and_tells_its_run(
    system: _System,
) -> None:
    """Extracted and final values both stay readable."""
    claim = await system.awaiting_review(net_amount_claimed="$1.00", phone="2395550142")

    submitted = await system.submit(_submission(claim))

    assert submitted.claim == await system.claims.get(claim.id)
    assert submitted.claim.state is ClaimState.REVIEWED
    assert submitted.signal_failure is None
    assert system.signals.sent == [(claim.id, token("t"))]
    assert not system.claims.waits_for_signal(claim.id)
    assert system.metrics.review_waits == [timedelta(minutes=20)]
    detail = await system.detail(claim)
    extracted = {v.key: v.normalised for v in detail.fields}
    final = {f.key: f.value for f in detail.reviewed}
    net = FieldKey.NET_AMOUNT_CLAIMED
    assert (extracted[net], final[net]) == ("1.00", "60790.55")
    assert final[FieldKey.PHONE] == "2395550142"


async def test_a_review_stands_when_its_run_cannot_be_told(system: _System) -> None:
    """The Adjuster's work counts for more than a run with nothing left to do."""
    claim = await system.awaiting_review()
    system.signals.failure = ReviewSignalFailedError(dependency="memory")

    submitted = await system.submit(_submission(claim))

    assert (await system.claims.get(claim.id)).state is ClaimState.REVIEWED
    assert submitted.signal_failure is system.signals.failure
    assert system.metrics.failed_signals == 1
    # What is left of it shows which run still waits.
    assert system.claims.waits_for_signal(claim.id)


async def test_a_used_token_that_stays_is_no_failure(system: _System) -> None:
    """Everything the Adjuster asked for has happened by then."""
    claim = await system.awaiting_review()
    system.claims.keeps_task_tokens = True

    submitted = await system.submit(_submission(claim))

    assert submitted.signal_failure is None
    assert system.metrics.failed_signals == 0


async def test_an_incomplete_review_changes_nothing(system: _System) -> None:
    """The Adjuster goes on where they were."""
    claim = await system.awaiting_review()

    with pytest.raises(IncompleteReviewError, match="1 field") as caught:
        await system.submit(_submission(claim, date_of_loss="soon"))

    assert [p.field for p in caught.value.field_problems()] == ["date_of_loss"]
    assert (await system.claims.get(claim.id)).state is ClaimState.AWAITING_REVIEW
    assert system.signals.sent == []


async def test_a_likely_duplicate_has_to_be_checked_first(system: _System) -> None:
    """By a person: nothing is merged or refused because of it."""
    other = await system.claims.open(new_claim())
    claim = await system.awaiting_review(
        policy_number="FL12345678", date_of_loss="04/30/2026"
    )
    found = (await system.claims.get(claim.id)).likely_duplicate
    assert found is not None
    assert (found.number, found.opened_by) == (other.number, "Dana Reyes")

    with pytest.raises(UnacknowledgedDuplicateError) as caught:
        await system.submit(_submission(claim))

    assert [p.field for p in caught.value.field_problems()] == [
        "duplicate_acknowledged"
    ]
    assert str(claim.id) in str(caught.value)
    assert (await system.claims.get(claim.id)).state is ClaimState.AWAITING_REVIEW
    await system.submit(replace(_submission(claim), is_duplicate_acknowledged=True))
    checked = (await system.claims.get(claim.id)).likely_duplicate
    assert checked is not None
    assert checked.acknowledged_at == LATER


async def test_a_review_of_a_document_replaced_meanwhile_is_refused(
    system: _System,
) -> None:
    """The Adjuster decided about values that aren't there any more."""
    claim = await system.awaiting_review()
    seen = upload_of(claim)
    later = replacement(claim)
    await system.claims.replace_upload(later)
    await system.claims.receive(receipt(later.upload))
    await system.claims.record(extraction(later.upload), task_token=token("t2"))

    with pytest.raises(NotAwaitingReviewError):
        await system.submit(replace(_submission(claim), upload_id=seen.id))

    await system.submit(replace(_submission(claim), upload_id=later.upload.id))


async def test_a_typed_value_the_document_contradicts_is_a_correction_from_the_form(
    system: _System,
) -> None:
    """Accepting takes the document's; who typed the other one is still known."""
    claim = await system.claims.open(new_claim())
    attached = replacement(claim)
    await system.claims.replace_upload(attached)
    await system.claims.receive(receipt(attached.upload))
    read = {"policy_number": "TX87654321", "date_of_loss": "04/29/2026"}
    await system.claims.record(
        extraction(attached.upload, **read), task_token=token("t")
    )
    corrections = {
        k: v for k, v in REVIEWED_VALUES.items() if k not in {"date_of_loss"}
    }

    await system.submit(
        ReviewSubmission(
            caller=ADJUSTER,
            claim_id=claim.id,
            decisions=accept_all(**{**corrections, "policy_number": "FL 12345678"}),
        )
    )

    final = {f.key: f for f in (await system.detail(claim)).reviewed}
    kept, taken = final[FieldKey.POLICY_NUMBER], final[FieldKey.DATE_OF_LOSS]
    assert (kept.value, kept.origin) == ("FL12345678", ValueOrigin.FORM)
    assert (taken.value, taken.origin) == ("2026-04-29", ValueOrigin.EXTRACTION)


async def test_only_a_claim_that_awaits_review_can_be_reviewed(
    system: _System,
) -> None:
    """Not one still being read, and not twice."""
    opened = await system.claims.open(new_claim_by_upload())
    with pytest.raises(NotAwaitingReviewError):
        await system.submit(_submission(opened))
    claim = await system.awaiting_review()
    await system.submit(_submission(claim))

    with pytest.raises(NotAwaitingReviewError):
        await system.submit(_submission(claim))


async def test_another_adjusters_claim_does_not_exist_here(system: _System) -> None:
    """The same answer as for an id nobody has."""
    claim = await system.awaiting_review()

    with pytest.raises(ClaimNotFoundError):
        await system.submit(_submission(claim, caller=OTHER_ADJUSTER))


async def test_the_detail_shows_what_a_review_needs(system: _System) -> None:
    """The document's own address, and what doesn't add up."""
    claim = await system.awaiting_review(
        net_amount_claimed="$5.00",
        signature_present="true",
        date_signed="05/02/2026",
        **{"coverage_a.amount_claimed": "$4.00"},
    )

    detail = await system.detail(claim)

    assert [w.check for w in detail.warnings] == [CrossCheck.NET_AMOUNT_MISMATCH]
    assert detail.document is not None
    assert detail.document.url.endswith(
        f"{upload_of(claim).key}?versionId={receipt(upload_of(claim)).version_id}"
    )
    assert detail.document.expires_at == LATER + timedelta(minutes=5)
    assert (detail.reviewed, detail.failure) == ((), None)
    await system.submit(_submission(claim))
    assert (await system.detail(claim)).warnings == ()


@pytest.mark.parametrize(
    ("read", "expected"),
    [
        (
            {"signature_present": "true", "date_signed": "07/12/2026"},
            [(CrossCheck.SIGNED_LATE, ["date_signed", "date_of_loss"])],
        ),
        (
            {"signature_present": "false", "date_signed": "05/02/2026"},
            [(CrossCheck.UNSIGNED, ["signature_present"])],
        ),
        (
            {"signature_present": "true"},
            [(CrossCheck.UNDATED, ["date_signed"])],
        ),
        # Day 60 is still in time, and nothing says so.
        ({"signature_present": "true", "date_signed": "06/28/2026"}, []),
        (
            {"signature_present": "true", "date_signed": "06/29/2026"},
            [(CrossCheck.SIGNED_LATE, ["date_signed", "date_of_loss"])],
        ),
        (
            {},
            [
                (CrossCheck.UNSIGNED, ["signature_present"]),
                (CrossCheck.UNDATED, ["date_signed"]),
            ],
        ),
    ],
)
async def test_a_flawed_sworn_statement_is_pointed_out_before_and_after_the_review(
    system: _System, read: dict[str, str], expected: list[tuple[CrossCheck, list[str]]]
) -> None:
    """The Adjuster needs it again beside the settlement, and it blocks neither."""
    claim = await system.awaiting_review(None, date_of_loss="04/29/2026", **read)

    before = await system.detail(claim)
    # Accepts what was read of the sworn statement.
    await system.submit(_submission(claim))
    after = await system.detail(claim)

    assert after.claim.state is ClaimState.REVIEWED
    for detail in (before, after):
        assert [(w.check, list(w.fields)) for w in detail.warnings] == expected


async def test_after_the_review_the_sworn_statement_is_what_the_adjuster_said(
    system: _System,
) -> None:
    """A misread signature or date would otherwise be warned of for ever."""
    claim = await system.awaiting_review(
        date_of_loss="04/29/2026", signature_present="false", date_signed="07/12/2026"
    )

    await system.submit(
        _submission(claim, signature_present="true", date_signed="05/13/2026")
    )

    assert (await system.detail(claim)).warnings == ()


async def test_a_sworn_statement_nobody_could_read_is_judged_after_the_review(
    system: _System,
) -> None:
    """Before it, "no signature found" would say that somebody had looked."""
    claim = await system.awaiting_review(ExtractionFailure.TOO_MANY_PAGES)

    before = (await system.detail(claim)).warnings
    await system.submit(_submission(claim))
    after = (await system.detail(claim)).warnings

    assert before == ()
    assert [w.check for w in after] == [CrossCheck.UNSIGNED, CrossCheck.UNDATED]


async def test_a_document_that_has_not_arrived_has_no_link(system: _System) -> None:
    """It would lead nowhere."""
    claim = await system.claims.open(new_claim_by_upload())

    assert (await system.detail(claim)).document is None


async def test_a_failed_extraction_says_why(system: _System) -> None:
    """The Adjuster can put most of them right with another file."""
    claim = await system.awaiting_review(ExtractionFailure.TOO_MANY_PAGES)

    assert (await system.detail(claim)).failure is ExtractionFailure.TOO_MANY_PAGES

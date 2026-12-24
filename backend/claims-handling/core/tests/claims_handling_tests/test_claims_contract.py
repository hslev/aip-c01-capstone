"""The ``Claims`` port behaves the same in memory and on Postgres.

One long module, because a port has one contract suite, and this is the largest port.
"""

import asyncio
import uuid
from abc import ABC, abstractmethod
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, override

import pytest
from botocore.exceptions import ReadTimeoutError

from capstone_platform.named_queries import load_queries
from claims_handling.adapters import InMemoryClaims
from claims_handling.adapters.postgres import QUERIES, PostgresClaims
from claims_handling.application import (
    AwaitedRun,
    ClaimAlreadyOpenedError,
    ClaimId,
    ClaimNotFoundError,
    ClaimsUnavailableError,
)
from claims_handling.domain import (
    Box,
    ClaimState,
    ExtractionFailure,
    FieldKey,
    FieldOrigin,
    FieldValue,
    LikelyDuplicate,
    NotAcceptingUploadsError,
    NotAwaitingReviewError,
    Upload,
    UploadId,
)

from .builders import (
    ADJUSTER,
    NOON,
    OTHER_ADJUSTER,
    extraction,
    failed_extraction,
    new_claim,
    new_claim_by_upload,
    receipt,
    replacement,
    review,
    token,
    upload_of,
)

if TYPE_CHECKING:
    from types_boto3_rds_data import RDSDataServiceClient

    from capstone_platform.data_api import DataApi
    from claims_handling.application import Claims


class ClaimsContract(ABC):
    """What every implementation of ``Claims`` does."""

    @abstractmethod
    @pytest.fixture
    def claims(self) -> Claims:
        """The implementation under test, holding no Claims."""

    @abstractmethod
    @pytest.fixture
    def forgetful_claims(self) -> Claims:
        """The same, but the first open is stored and its answer lost."""

    async def test_an_opened_claim_reads_back_the_same(self, claims: Claims) -> None:
        """The answer to an open is what the next read shows."""
        opened = await claims.open(new_claim())

        assert await claims.get(opened.id) == opened

    async def test_a_claim_nobody_opened_is_not_found(self, claims: Claims) -> None:
        """A correct "no" is not an outage."""
        with pytest.raises(ClaimNotFoundError):
            await claims.get(ClaimId(uuid.uuid7()))

    async def test_a_failed_open_leaves_no_gap_in_the_numbers(
        self, claims: Claims
    ) -> None:
        """A missing number would look like a Claim that somebody removed."""
        first = await claims.open(new_claim())
        with pytest.raises(ClaimAlreadyOpenedError):
            await claims.open(replace(new_claim(), id=first.id))
        second = await claims.open(new_claim())

        assert [str(first.number), str(second.number)] == [
            "CLM-2026-000001",
            "CLM-2026-000002",
        ]

    async def test_a_repeated_open_returns_the_claim_it_opened(
        self, claims: Claims
    ) -> None:
        """The database outlives every other memory of the request, a year's end too."""
        first = await claims.open(new_claim(idempotency_key="k"))
        again = await claims.open(
            new_claim(idempotency_key="k", opened_at=datetime(2027, 1, 1, tzinfo=UTC))
        )

        assert again == first
        assert await _next_numbers(claims) == ["CLM-2026-000002", "CLM-2027-000001"]

    async def test_a_retry_after_a_lost_answer_returns_the_stored_claim(
        self, forgetful_claims: Claims
    ) -> None:
        """The caller saw a failure, so it can't know that the Claim is open."""
        lost = new_claim(idempotency_key="k")
        with pytest.raises(ClaimsUnavailableError):
            await forgetful_claims.open(lost)

        retried = await forgetful_claims.open(new_claim(idempotency_key="k"))

        assert (retried.id, str(retried.number)) == (lost.id, "CLM-2026-000001")
        assert await _next_numbers(forgetful_claims) == [
            "CLM-2026-000002",
            "CLM-2027-000001",
        ]

    async def test_racing_opens_with_one_key_open_one_claim(
        self, claims: Claims
    ) -> None:
        """Whichever wins, the others get its Claim and give their numbers back."""
        opened = await asyncio.gather(
            *(
                claims.open(new_claim(idempotency_key="k", opened_at=at))
                for at in [NOON, datetime(2027, 1, 1, tzinfo=UTC)] * 2
            )
        )

        (winner,) = set(opened)
        assert await claims.assigned_to(ADJUSTER, before=None, limit=9) == (winner,)
        assert await _next_numbers(claims) == [
            f"CLM-{year}-00000{2 if winner.number.year == year else 1}"
            for year in (2026, 2027)
        ]

    async def test_each_utc_year_counts_from_one(self, claims: Claims) -> None:
        """The number names its year, so years must not share a counter."""
        await claims.open(new_claim())
        next_year = await claims.open(
            new_claim(opened_at=datetime(2027, 1, 1, tzinfo=UTC))
        )

        assert str(next_year.number) == "CLM-2027-000001"

    async def test_an_adjusters_claims_come_newest_first_and_in_pages(
        self, claims: Claims
    ) -> None:
        """Only theirs, however many others lie between them."""
        mine = []
        for _ in range(3):
            mine.append(await claims.open(new_claim()))
            await claims.open(new_claim(opener=OTHER_ADJUSTER))

        first = await claims.assigned_to(ADJUSTER, before=None, limit=2)
        rest = await claims.assigned_to(ADJUSTER, before=first[-1].id, limit=2)

        assert [*first, *rest] == mine[::-1]

    async def test_a_claim_opened_by_upload_waits_for_one_document(
        self, claims: Claims
    ) -> None:
        """A retry must lead to the same upload, or the first file would be lost."""
        opened = await claims.open(new_claim_by_upload(idempotency_key="k"))
        again = await claims.open(new_claim_by_upload(idempotency_key="k"))

        assert opened.current_upload_id is not None
        assert again == opened == await claims.get(opened.id)
        assert await claims.field_values(opened.id) == ()

    async def test_only_the_run_that_received_an_upload_goes_on(
        self, claims: Claims
    ) -> None:
        """S3 and EventBridge may deliver one event twice; a run may also be retried."""
        claim = await claims.open(new_claim_by_upload())
        upload = upload_of(claim)

        first = await claims.receive(receipt(upload, execution="run-1"))
        other = await claims.receive(receipt(upload, execution="run-2"))
        retried = await claims.receive(receipt(upload, execution="run-1"))

        assert (first, other, retried) == (True, False, True)
        received = await claims.get(claim.id)
        assert received.state is ClaimState.EXTRACTING
        assert claim.document_version is None
        assert received.document_version == receipt(upload).version_id

    async def test_of_runs_that_race_for_an_upload_one_goes_on(
        self, claims: Claims
    ) -> None:
        """Two runs would pay for two extractions of one page."""
        upload = upload_of(await claims.open(new_claim_by_upload()))

        went_on = await asyncio.gather(
            *(claims.receive(receipt(upload, execution=f"run-{n}")) for n in range(4))
        )

        assert sorted(went_on) == [False, False, False, True]

    async def test_an_upload_no_claim_waits_for_is_not_received(
        self, claims: Claims
    ) -> None:
        """An object may outlive its Claim, or carry another Claim's id."""
        waiting = upload_of(await claims.open(new_claim_by_upload()))
        by_form = await claims.open(new_claim())

        for upload in (
            Upload(claim_id=by_form.id, id=waiting.id),
            Upload(claim_id=waiting.claim_id, id=UploadId(uuid.uuid7())),
            Upload(claim_id=ClaimId(uuid.uuid7()), id=waiting.id),
        ):
            assert not await claims.receive(receipt(upload))

    async def test_recorded_fields_and_the_new_state_appear_together(
        self, claims: Claims
    ) -> None:
        """Awaiting Review without its fields would be an empty review."""
        claim = await claims.open(new_claim_by_upload())
        upload = upload_of(claim)
        await claims.receive(receipt(upload))
        read = extraction(
            upload, policyholder_name="Marisol Vance", date_of_loss="Tuesday"
        )
        box = Box(page=1, left=0.25, top=0.5, width=0.125, height=0.0625)
        read = replace(
            read,
            fields=(
                *(replace(f, boxes=(box,)) for f in read.fields[:2]),
                *read.fields[2:],
            ),
        )

        assert await claims.record(read, task_token=token("t"))

        after = await claims.get(claim.id)
        assert after.state is ClaimState.AWAITING_REVIEW
        assert after.policyholder_name == "Marisol Vance"
        assert await claims.field_values(claim.id) == tuple(
            FieldValue(
                key=field.key,
                origin=FieldOrigin.EXTRACTION,
                raw=field.raw,
                normalised=field.normalised,
                confidence=field.confidence,
                boxes=field.boxes,
            )
            for field in read.fields
        )

    async def test_fields_are_recorded_once_and_the_last_token_counts(
        self, claims: Claims
    ) -> None:
        """A task whose answer was lost runs again, with another token."""
        upload = upload_of(await claims.open(new_claim_by_upload()))
        early = await claims.record(
            extraction(upload, phone="2395550100"), task_token=token("t0")
        )
        await claims.receive(receipt(upload))

        first = await claims.record(
            extraction(upload, phone="2395550142"), task_token=token("t1")
        )
        again = await claims.record(
            extraction(upload, phone="2395550199"), task_token=token("t2")
        )
        gave_up = await claims.record(failed_extraction(upload), task_token=token("t3"))

        assert (early, first, again, gave_up) == (False, True, True, True)
        phones = [
            value.normalised
            for value in await claims.field_values(upload.claim_id)
            if value.key is FieldKey.PHONE
        ]
        assert phones == ["2395550142"]
        assert (await claims.get(upload.claim_id)).extraction_failure is None
        run = await claims.finish_review(review(upload.claim_id, upload_id=upload.id))
        assert run.task_token == token("t3")

    async def test_a_failed_extraction_awaits_review_without_fields(
        self, claims: Claims
    ) -> None:
        """The Adjuster types what the paper says, and sees why they have to."""
        claim = await claims.open(new_claim_by_upload())
        upload = upload_of(claim)
        await claims.receive(receipt(upload))

        assert await claims.record(failed_extraction(upload), task_token=token("t"))

        after = await claims.get(claim.id)
        assert after.state is ClaimState.AWAITING_REVIEW
        assert after.extraction_failure is ExtractionFailure.NOT_A_PDF
        assert await claims.field_values(claim.id) == ()

    async def test_a_failed_redaction_shows_until_the_document_is_replaced(
        self, claims: Claims
    ) -> None:
        """The fields are there all the same; only the note says what is missing."""
        claim = await claims.open(new_claim_by_upload())
        read = extraction(upload_of(claim), policyholder_name="Marisol Vance")
        await claims.receive(receipt(read.upload))
        waiting = await claims.get(claim.id)

        await claims.record(replace(read, redaction=None), task_token=token("t1"))
        await claims.record(read, task_token=token("t2"))

        after = await claims.get(claim.id)
        assert after.state is ClaimState.AWAITING_REVIEW
        assert (waiting.has_redaction_failed, after.has_redaction_failed) == (
            False,
            True,
        )
        assert await claims.assigned_to(ADJUSTER, before=None, limit=9) == (after,)
        assert len(await claims.field_values(claim.id)) == len(read.fields)
        await claims.replace_upload(replacement(claim))
        assert not (await claims.get(claim.id)).has_redaction_failed

    async def test_a_document_that_was_never_read_has_no_failed_redaction(
        self, claims: Claims
    ) -> None:
        """Nor has one with a Redacted Copy: one reason at a time."""
        unread = upload_of(await claims.open(new_claim_by_upload()))
        copied = upload_of(await claims.open(new_claim_by_upload()))
        await claims.receive(receipt(unread))
        await claims.receive(receipt(copied))

        await claims.record(failed_extraction(unread), task_token=token("t1"))
        await claims.record(extraction(copied), task_token=token("t2"))

        for upload in (unread, copied):
            assert not (await claims.get(upload.claim_id)).has_redaction_failed

    async def test_a_finished_review_is_what_the_claim_says_from_then_on(
        self, claims: Claims
    ) -> None:
        """The extracted values stay beside it, to see what was changed."""
        claim = await claims.open(new_claim_by_upload())
        upload = upload_of(claim)
        await _await_review(claims, upload, policyholder_name="Mansol Vance")
        read = await claims.field_values(claim.id)
        finished = review(claim.id, upload_id=upload.id, at=NOON + timedelta(hours=1))

        run = await claims.finish_review(finished)

        assert run == AwaitedRun(task_token=token("t"), waiting_since=NOON)
        assert token("t") not in repr(run)
        after = await claims.get(claim.id)
        assert after.state is ClaimState.REVIEWED
        assert after.policyholder_name == "Marisol Vance"
        assert await claims.assigned_to(ADJUSTER, before=None, limit=9) == (after,)
        assert await claims.reviewed_fields(claim.id) == finished.fields
        assert await claims.field_values(claim.id) == read

    async def test_of_reviews_that_race_one_is_stored(self, claims: Claims) -> None:
        """Two tabs, or a double click: the loser learns that it is over."""
        upload = upload_of(await claims.open(new_claim_by_upload()))
        await _await_review(claims, upload)

        outcomes = await asyncio.gather(
            *(
                claims.finish_review(review(upload.claim_id, upload_id=upload.id))
                for _ in range(4)
            ),
            return_exceptions=True,
        )

        assert sorted(type(outcome).__name__ for outcome in outcomes) == [
            "AwaitedRun",
            *["NotAwaitingReviewError"] * 3,
        ]
        late = await claims.record(extraction(upload), task_token=token("t9"))
        assert not late

    async def test_only_the_fields_somebody_saw_can_be_reviewed(
        self, claims: Claims
    ) -> None:
        """Not before they are there, and not those of another upload."""
        upload = upload_of(await claims.open(new_claim_by_upload()))
        early = review(upload.claim_id, upload_id=upload.id)
        with pytest.raises(NotAwaitingReviewError):
            await claims.finish_review(early)
        await _await_review(claims, upload)

        with pytest.raises(NotAwaitingReviewError):
            await claims.finish_review(
                review(upload.claim_id, upload_id=UploadId(uuid.uuid7()))
            )

    async def test_forgetting_a_token_is_harmless_to_repeat(
        self, claims: Claims
    ) -> None:
        """It only tidies up after a signal."""
        upload = upload_of(await claims.open(new_claim_by_upload()))
        await _await_review(claims, upload)

        await claims.forget_task_token(upload.claim_id, task_token=token("another"))
        await claims.forget_task_token(upload.claim_id, task_token=token("t"))
        await claims.forget_task_token(upload.claim_id, task_token=token("t"))

        run = await claims.finish_review(review(upload.claim_id, upload_id=upload.id))
        assert run.task_token is None

    async def test_a_document_can_follow_a_form(self, claims: Claims) -> None:
        """The Claim waits for it as one opened by upload does."""
        claim = await claims.open(new_claim())
        attached = replacement(claim)

        assert await claims.replace_upload(attached) == ()

        waiting = await claims.get(claim.id)
        assert (waiting.state, waiting.current_upload_id) == (
            ClaimState.OPENED,
            attached.upload.id,
        )
        assert await claims.receive(receipt(attached.upload))

    async def test_a_replaced_document_counts_for_nothing_any_more(
        self, claims: Claims
    ) -> None:
        """Its fields, its name, its late events and its Review all end with it."""
        claim = await claims.open(new_claim_by_upload())
        old = upload_of(claim)
        await _await_review(claims, old, policyholder_name="Marisol Vance")
        later = replacement(claim)

        runs = await claims.replace_upload(later)

        assert runs == (AwaitedRun(task_token=token("t"), waiting_since=NOON),)
        assert await claims.get(claim.id) == replace(
            claim, current_upload_id=later.upload.id
        )
        assert await claims.field_values(claim.id) == ()
        assert not await claims.receive(receipt(old))
        assert not await claims.record(extraction(old), task_token=token("t2"))
        with pytest.raises(NotAwaitingReviewError):
            await claims.finish_review(review(claim.id, upload_id=old.id))
        await _await_review(claims, later.upload)
        with pytest.raises(NotAwaitingReviewError):
            await claims.finish_review(review(claim.id, upload_id=old.id))
        await claims.finish_review(review(claim.id, upload_id=later.upload.id))

    async def test_a_failed_extraction_is_forgotten_with_its_document(
        self, claims: Claims
    ) -> None:
        """The next document starts without a reason to give up."""
        claim = await claims.open(new_claim_by_upload())
        upload = upload_of(claim)
        await claims.receive(receipt(upload))
        await claims.record(failed_extraction(upload), task_token=token("t"))

        await claims.replace_upload(replacement(claim))

        assert (await claims.get(claim.id)).extraction_failure is None

    async def test_a_run_nobody_told_comes_back_with_the_next_replacement(
        self, claims: Claims
    ) -> None:
        """So that a request whose answer was lost can be repeated."""
        claim = await claims.open(new_claim_by_upload())
        await _await_review(claims, upload_of(claim))
        first = await claims.replace_upload(replacement(claim))

        again = await claims.replace_upload(replacement(claim))
        await claims.forget_task_token(claim.id, task_token=token("t"))
        told = await claims.replace_upload(replacement(claim))

        assert again == first
        assert told == ()

    async def test_a_document_being_read_or_reviewed_stays(
        self, claims: Claims
    ) -> None:
        """An extraction is paid for, and a Review is the Adjuster's word."""
        claim = await claims.open(new_claim_by_upload())
        upload = upload_of(claim)
        await claims.receive(receipt(upload))
        with pytest.raises(NotAcceptingUploadsError):
            await claims.replace_upload(replacement(claim))
        await _await_review(claims, upload)
        await claims.finish_review(review(claim.id, upload_id=upload.id))

        with pytest.raises(NotAcceptingUploadsError):
            await claims.replace_upload(replacement(claim))

        assert (await claims.get(claim.id)).current_upload_id == upload.id

    async def test_of_replacements_that_race_the_last_one_counts(
        self, claims: Claims
    ) -> None:
        """Two tabs get two grants, and one of the documents is taken in."""
        claim = await claims.open(new_claim())
        rivals = [replacement(claim) for _ in range(3)]

        await asyncio.gather(*(claims.replace_upload(rival) for rival in rivals))

        received = [await claims.receive(receipt(rival.upload)) for rival in rivals]
        assert sorted(received) == [False, False, True]

    async def test_a_form_that_names_a_known_loss_points_at_its_earliest_claim(
        self, claims: Claims
    ) -> None:
        """Whoever opened it, and one way only: the earlier Claim stays as it was."""
        first = await claims.open(
            new_claim(opener=OTHER_ADJUSTER, opener_name="Sam Ortiz")
        )
        later = NOON + timedelta(minutes=1)
        second = await claims.open(new_claim(opened_at=later))
        third = await claims.open(new_claim(opened_at=later + timedelta(minutes=1)))
        other_loss = await claims.open(new_claim(policy_number="FL99999999"))

        expected = LikelyDuplicate(
            number=first.number, opened_by="Sam Ortiz", acknowledged_at=None
        )
        assert (second.likely_duplicate, third.likely_duplicate) == (expected,) * 2
        assert first.likely_duplicate is None
        assert await claims.get(second.id) == second
        assert await claims.assigned_to(ADJUSTER, before=None, limit=2) == (
            other_loss,
            third,
        )

    async def test_a_document_that_names_a_known_loss_points_at_its_claim(
        self, claims: Claims
    ) -> None:
        """Also when the other Claim came later: nobody has been told yet."""
        claim = await claims.open(new_claim_by_upload())
        other = await claims.open(new_claim(opened_at=NOON + timedelta(hours=1)))
        assert (await claims.get(claim.id)).likely_duplicate is None

        await _await_review(
            claims,
            upload_of(claim),
            policy_number="FL12345678",
            date_of_loss="04/30/2026",
        )

        found = (await claims.get(claim.id)).likely_duplicate
        assert found is not None
        assert found.number == other.number

    async def test_the_typed_loss_and_the_read_one_are_both_looked_up(
        self, claims: Claims
    ) -> None:
        """Either may be the wrong one, so each can be a duplicate."""
        by_form = await claims.open(new_claim())
        of_document = await claims.open(
            new_claim(policy_number="TX87654321", opened_at=NOON + timedelta(minutes=1))
        )
        at = NOON + timedelta(hours=1)
        read_only = await claims.open(
            new_claim(policy_number="LA55555555", opened_at=at)
        )
        both = await claims.open(new_claim(opened_at=at))
        for claim in (read_only, both):
            attached = replacement(claim)
            await claims.replace_upload(attached)
            await _await_review(
                claims,
                attached.upload,
                policy_number="TX87654321",
                date_of_loss="04/30/2026",
            )

        found = [(await claims.get(c.id)).likely_duplicate for c in (read_only, both)]

        assert [d.number for d in found if d is not None] == [
            of_document.number,
            by_form.number,
        ]

    async def test_two_claims_never_point_at_each_other(self, claims: Claims) -> None:
        """The first Claim's Adjuster would have to confirm it is no duplicate."""
        first = await claims.open(new_claim())
        second = await claims.open(new_claim(opened_at=NOON + timedelta(minutes=1)))
        attached = replacement(first)

        await claims.replace_upload(attached)

        assert (await claims.get(first.id)).likely_duplicate is None
        await _await_review(
            claims,
            attached.upload,
            policy_number="FL12345678",
            date_of_loss="04/30/2026",
        )
        assert (await claims.get(first.id)).likely_duplicate is None
        found = (await claims.get(second.id)).likely_duplicate
        assert found is not None
        assert found.number == first.number

    async def test_of_two_documents_of_one_loss_at_once_one_points_at_the_other(
        self, claims: Claims
    ) -> None:
        """Neither would see the other's values, and nothing looks again later."""
        opened = [await claims.open(new_claim_by_upload()) for _ in range(2)]

        await asyncio.gather(
            *(
                _await_review(
                    claims,
                    upload_of(claim),
                    policy_number="FL12345678",
                    date_of_loss="04/30/2026",
                )
                for claim in opened
            )
        )

        found = [(await claims.get(claim.id)).likely_duplicate for claim in opened]
        assert len([d for d in found if d is not None]) == 1

    async def test_a_replaced_document_takes_its_duplicate_along(
        self, claims: Claims
    ) -> None:
        """It may have been the wrong paper altogether."""
        await claims.open(new_claim())
        claim = await claims.open(new_claim_by_upload())
        known = {"policy_number": "FL12345678", "date_of_loss": "04/30/2026"}
        await _await_review(claims, upload_of(claim), **known)
        assert (await claims.get(claim.id)).likely_duplicate is not None
        later = replacement(claim)

        await claims.replace_upload(later)

        assert (await claims.get(claim.id)).likely_duplicate is None
        await _await_review(claims, later.upload, policy_number="TX87654321")
        assert (await claims.get(claim.id)).likely_duplicate is None

    async def test_a_checked_duplicate_says_when(self, claims: Claims) -> None:
        """What the Adjuster confirmed is part of the Review."""
        await claims.open(new_claim())
        claim = await claims.open(new_claim())
        attached = replacement(claim)
        await claims.replace_upload(attached)
        await _await_review(claims, attached.upload)

        await claims.finish_review(
            review(
                claim.id, upload_id=attached.upload.id, is_duplicate_acknowledged=True
            )
        )

        found = (await claims.get(claim.id)).likely_duplicate
        assert found is not None
        assert found.acknowledged_at == NOON

    async def test_a_removed_claim_is_nobodys_duplicate(self, claims: Claims) -> None:
        """The later Claim outlives the one it pointed at."""
        first = await claims.open(new_claim())
        second = await claims.open(new_claim())

        await claims.remove(
            first.id, adjuster=ADJUSTER, opened_before=NOON + timedelta(seconds=1)
        )

        assert (await claims.get(second.id)).likely_duplicate is None

    async def test_typed_values_are_fields_too(self, claims: Claims) -> None:
        """Review will show them beside the document's."""
        claim = await claims.open(new_claim())

        values = await claims.field_values(claim.id)

        assert [(v.key, v.origin, v.raw, v.normalised) for v in values] == [
            ("policy_number", "form", "fl 12345678", "FL12345678"),
            ("property_state", "form", "FL", "FL"),
            ("date_of_loss", "form", "2026-04-30", "2026-04-30"),
        ]

    async def test_an_adjusters_claims_opened_before_a_moment(
        self, claims: Claims
    ) -> None:
        """Strictly before, and never another Adjuster's: these may be removed."""
        old = await claims.open(new_claim(opened_at=NOON - timedelta(seconds=1)))
        await claims.open(new_claim(opened_at=NOON))
        await claims.open(
            new_claim(opener=OTHER_ADJUSTER, opened_at=NOON - timedelta(days=9))
        )

        assert await claims.opened_before(NOON, adjuster=ADJUSTER) == (old.id,)

    async def test_a_claims_unfinished_runs_read_its_document_or_wait_for_its_review(
        self, claims: Claims
    ) -> None:
        """One that waits counts until it was told, for a replaced document too."""
        claim = await claims.open(new_claim_by_upload())
        other = await claims.open(new_claim_by_upload())
        first, others = receipt(upload_of(claim)), receipt(upload_of(other))
        assert await claims.unfinished_runs(claim.id) == ()
        await claims.receive(first)
        assert await claims.unfinished_runs(claim.id) == (first.execution_arn,)
        await claims.record(extraction(first.upload), task_token=token("first"))
        await claims.receive(others)
        await claims.record(extraction(others.upload), task_token=token("others"))
        await claims.replace_upload(replacement(claim))
        second = receipt(upload_of(await claims.get(claim.id)), execution="run-2")
        await claims.receive(second)

        both = await claims.unfinished_runs(claim.id)
        await claims.record(extraction(second.upload), task_token=token("second"))
        still_both = await claims.unfinished_runs(claim.id)
        await claims.forget_task_token(claim.id, task_token=token("first"))
        left = await claims.unfinished_runs(claim.id)

        assert set(both) == {first.execution_arn, second.execution_arn}
        assert set(still_both) == set(both)
        assert left == (second.execution_arn,)

    async def test_a_removed_claim_takes_everything_known_of_it_along(
        self, claims: Claims
    ) -> None:
        """Its document and its fields hold the same personal data as the Claim."""
        claim = await claims.open(new_claim_by_upload())
        upload = upload_of(claim)
        await claims.receive(receipt(upload))
        await _await_review(claims, upload)
        await claims.finish_review(review(claim.id, upload_id=upload.id))
        kept = await claims.open(new_claim())
        after = NOON + timedelta(seconds=1)

        removed = await claims.remove(claim.id, adjuster=ADJUSTER, opened_before=after)
        again = await claims.remove(claim.id, adjuster=ADJUSTER, opened_before=after)

        assert (removed, again) == (True, False)
        with pytest.raises(ClaimNotFoundError):
            await claims.get(claim.id)
        assert await claims.field_values(claim.id) == ()
        assert await claims.reviewed_fields(claim.id) == ()
        assert not await claims.receive(receipt(upload))
        assert await claims.assigned_to(ADJUSTER, before=None, limit=9) == (kept,)

    async def test_a_claim_that_is_not_that_adjusters_or_not_that_old_stays(
        self, claims: Claims
    ) -> None:
        """Removing checks again by itself, whatever its caller believed."""
        claim = await claims.open(new_claim())
        after = NOON + timedelta(seconds=1)

        assert not await claims.remove(
            claim.id, adjuster=OTHER_ADJUSTER, opened_before=after
        )
        assert not await claims.remove(claim.id, adjuster=ADJUSTER, opened_before=NOON)
        assert await claims.get(claim.id) == claim


async def _await_review(claims: Claims, upload: Upload, **raw: str) -> None:
    await claims.receive(receipt(upload))
    assert await claims.record(extraction(upload, **raw), task_token=token("t"))


async def _next_numbers(claims: Claims) -> list[str]:
    # What 2026 and 2027 give next, which shows a gap or a number used twice.
    return [
        str((await claims.open(new_claim(opened_at=at))).number)
        for at in (NOON, datetime(2027, 1, 1, tzinfo=UTC))
    ]


class _LosesFirstCommitAnswer:
    """The real client, but the answer to its first commit never arrives."""

    def __init__(self, client: RDSDataServiceClient) -> None:
        self._client = client
        self._lost = False

    def __getattr__(self, name: str) -> object:
        return getattr(self._client, name)

    def commit_transaction(self, **request: str) -> object:
        answer = self._client.commit_transaction(**request)
        if not self._lost:
            self._lost = True
            raise ReadTimeoutError(endpoint_url="rds-data")
        return answer


class TestInMemoryClaims(ClaimsContract):
    """The fake that every use-case and entrypoint test runs on."""

    @override
    @pytest.fixture
    def claims(self) -> Claims:
        """An empty fake."""
        return InMemoryClaims()

    @override
    @pytest.fixture
    def forgetful_claims(self) -> Claims:
        """A fake told to lose one answer."""
        claims = InMemoryClaims()
        claims.lose_next_answer = True
        return claims


@pytest.mark.integration
class TestPostgresClaims(ClaimsContract):
    """The real adapter, on Postgres behind Floci's Data API."""

    @override
    @pytest.fixture
    def claims(self, claims_database: DataApi) -> Claims:
        """The adapter on this test's own migrated database."""
        return PostgresClaims(database=claims_database, queries=load_queries(QUERIES))

    @override
    @pytest.fixture
    def forgetful_claims(self, claims_database: DataApi) -> Claims:
        """The adapter behind a client that times out on a commit that worked."""
        lossy = _LosesFirstCommitAnswer(claims_database.client)
        return PostgresClaims(
            database=replace(claims_database, client=lossy),
            queries=load_queries(QUERIES),
        )

    async def test_a_redacted_copy_is_a_key_and_counts(
        self, claims: Claims, claims_database: DataApi
    ) -> None:
        """Nobody reads them yet, so the port has no way to ask."""
        upload = upload_of(await claims.open(new_claim_by_upload()))
        await claims.receive(receipt(upload))

        await claims.record(extraction(upload), task_token=token("t"))

        assert await claims_database.execute(
            "SELECT redacted_key, pii_entity_counts FROM proof_of_loss_documents", {}
        ) == [
            {
                "redacted_key": f"redacted/{upload.claim_id}/{upload.id}.txt",
                "pii_entity_counts": {"NAME": 2, "ADDRESS": 1},
            }
        ]

    async def test_a_failure_stored_by_its_errors_name_still_reads(
        self, claims: Claims, claims_database: DataApi
    ) -> None:
        """The first version stored that name, and its rows are still there."""
        upload = upload_of(await claims.open(new_claim_by_upload()))
        await claims.receive(receipt(upload))
        await claims.record(failed_extraction(upload), task_token=token("t"))
        await claims_database.execute(
            "UPDATE proof_of_loss_documents"
            " SET extraction_failure = 'NotAProofOfLossError'",
            {},
        )

        after = await claims.get(upload.claim_id)

        assert after.extraction_failure is ExtractionFailure.NOT_A_PROOF_OF_LOSS

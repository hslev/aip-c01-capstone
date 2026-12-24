"""From an arrived document to a Claim that waits for review."""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from claims_handling.adapters import (
    InMemoryClaims,
    InMemoryMetrics,
    InMemoryReviewSignals,
    Uuid7Ids,
)
from claims_handling.application import (
    AbandonedExtraction,
    ArrivedDocument,
    ExtractionFailure,
    ExtractionRequest,
    FinishedExtraction,
    FinishedJob,
    OpenClaim,
    ReceiveUpload,
    RecordExtraction,
    RecordFailedExtraction,
    StartedExtraction,
    StartExtraction,
)
from claims_handling.domain import (
    ClaimState,
    FieldKey,
    NotAPdfError,
    OverwrittenDocumentError,
    Reading,
    TooManyPagesError,
    UnknownDocumentKeyError,
    Upload,
    UploadId,
)

from .builders import FixedClock, open_by_upload, redaction, token, upload_of

if TYPE_CHECKING:
    from collections.abc import Mapping

    from claims_handling.domain import Claim

PDF = b"%PDF-1.7 and so on"


class StoredDocument:
    """Implements ``Documents`` with one document."""

    def __init__(self, content: bytes, *, newest: str = "v1") -> None:
        """Keep the bytes, their newest version, and which one was asked for."""
        self.content = content
        self.newest = newest
        self.asked_for = ""

    async def read(self, upload: Upload, *, version_id: str) -> bytes:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """The document, whatever version."""
        self.asked_for = version_id
        return self.content

    async def newest_version(self, upload: Upload) -> str:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """What it was made with."""
        return self.newest


class Pages:
    """Implements ``PageCounter``: a fixed answer."""

    def __init__(self, pages: int | None) -> None:
        """Say ``pages`` of every document."""
        self.pages = pages

    def count(self, pdf: bytes) -> int | None:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """The fixed answer."""
        return self.pages


class Jobs:
    """Implements ``Extractor``: every job is done and says the same."""

    def __init__(self, readings: Mapping[FieldKey, Reading] | None = None) -> None:
        """Keep what a document says and which jobs were started."""
        self.readings: Mapping[FieldKey, Reading] = {} if readings is None else readings
        self.started: list[str] = []

    async def start(self, upload: Upload, *, attempt: int) -> str:
        """Name the job after what it is for."""
        self.started.append(f"{upload.id}-{attempt}")
        return self.started[-1]

    async def check(self, job_id: str) -> FinishedJob | None:
        """Done at once."""
        return FinishedJob(results_key=f"extraction/{job_id}", seconds=1)

    async def read(self, results_key: str) -> Mapping[FieldKey, Reading]:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """What it was made with."""
        return self.readings


@pytest.fixture
def claims() -> InMemoryClaims:
    """No Claims yet."""
    return InMemoryClaims()


@pytest.fixture
async def claim(claims: InMemoryClaims) -> Claim:
    """A Claim that waits for its document."""
    opening = OpenClaim(claims=claims, clock=FixedClock(), ids=Uuid7Ids())
    return await opening(open_by_upload())


def _arrived(key: str, *, run: str = "run-1") -> ArrivedDocument:
    return ArrivedDocument(key=key, version_id="v1", etag="e1", execution_arn=run)


async def test_the_first_run_takes_the_upload_and_a_second_one_is_stale(
    claims: InMemoryClaims, claim: Claim
) -> None:
    """EventBridge may deliver an event twice, and a page costs money each time."""
    receive = ReceiveUpload(claims=claims, clock=FixedClock())
    arrived = _arrived(upload_of(claim).key)

    first = await receive(arrived)
    retried = await receive(arrived)
    redelivered = await receive(_arrived(upload_of(claim).key, run="run-2"))

    assert first.upload == upload_of(claim)
    assert (first.is_current, retried.is_current) == (True, True)
    assert not redelivered.is_current
    assert (await claims.get(claim.id)).state is ClaimState.EXTRACTING


@pytest.mark.parametrize("key", ["claims/readme.pdf", "extraction/x/job_metadata.json"])
async def test_an_object_no_grant_named_is_refused(
    claims: InMemoryClaims, key: str
) -> None:
    """Only something with rights to the bucket could have put it there."""
    receive = ReceiveUpload(claims=claims, clock=FixedClock())

    with pytest.raises(UnknownDocumentKeyError):
        await receive(_arrived(key))


@pytest.mark.parametrize("pages", [1, 5])
async def test_a_short_pdf_is_read_in_the_version_that_arrived(
    claim: Claim, pages: int
) -> None:
    """A later upload to the same key is another version."""
    documents, jobs = StoredDocument(PDF, newest="v7"), Jobs()
    start = StartExtraction(
        documents=documents, pages=Pages(pages), extractor=jobs, page_limit=5
    )
    upload = upload_of(claim)

    job = await start(ExtractionRequest(upload=upload, version_id="v7", attempt=1))

    assert documents.asked_for == "v7"
    assert job == StartedExtraction(job_id=f"{upload.id}-1", pages=pages)


@pytest.mark.parametrize(
    ("content", "pages", "error"),
    [
        (b"PK a zip", 1, NotAPdfError),
        (b"", 1, NotAPdfError),
        (PDF, None, NotAPdfError),
        (PDF, 6, TooManyPagesError),
    ],
)
async def test_nothing_is_paid_for_a_document_we_would_not_read(
    claim: Claim, content: bytes, pages: int | None, error: type[Exception]
) -> None:
    """The browser says what type a file is, and BDA bills per page."""
    jobs = Jobs()
    start = StartExtraction(
        documents=StoredDocument(content),
        pages=Pages(pages),
        extractor=jobs,
        page_limit=5,
    )

    with pytest.raises(error, match=str(upload_of(claim).id)):
        await start(
            ExtractionRequest(upload=upload_of(claim), version_id="v1", attempt=0)
        )

    assert jobs.started == []


async def test_a_document_that_was_overwritten_after_its_check_is_not_read(
    claim: Claim,
) -> None:
    """BDA takes a key, not a version, so it would read what nobody checked."""
    jobs = Jobs()
    start = StartExtraction(
        documents=StoredDocument(PDF, newest="v8"),
        pages=Pages(1),
        extractor=jobs,
        page_limit=5,
    )
    upload = upload_of(claim)

    with pytest.raises(OverwrittenDocumentError, match=str(upload.id)):
        await start(ExtractionRequest(upload=upload, version_id="v7", attempt=0))

    assert jobs.started == []


async def test_every_field_is_stored_as_the_claim_moves_on(
    claims: InMemoryClaims, claim: Claim
) -> None:
    """Twice, as after a lost answer: the second time changes nothing."""
    upload = upload_of(claim)
    await ReceiveUpload(claims=claims, clock=FixedClock())(_arrived(upload.key))
    said = {
        FieldKey.POLICY_NUMBER: Reading(raw="FL 90417263", confidence=Decimal("0.9")),
        FieldKey.DATE_OF_LOSS: Reading(raw="last week", confidence=Decimal("0.4")),
    }
    signals = InMemoryReviewSignals()
    record = RecordExtraction(
        claims=claims,
        extractor=Jobs(said),
        signals=signals,
        metrics=InMemoryMetrics(),
        clock=FixedClock(),
    )

    for run in ("t1", "t2"):
        await record(
            FinishedExtraction(
                upload=upload,
                results_key="extraction/x",
                redaction=redaction(upload),
                task_token=token(run),
            )
        )

    values = {v.key: v for v in await claims.field_values(claim.id)}
    assert len(values) == len(FieldKey)
    assert values[FieldKey.POLICY_NUMBER].normalised == "FL90417263"
    unreadable = values[FieldKey.DATE_OF_LOSS]
    assert (unreadable.raw, unreadable.normalised) == ("last week", None)
    assert (await claims.get(claim.id)).state is ClaimState.AWAITING_REVIEW
    # The run waits now; only a Review may let it go on.
    assert signals.sent == []


async def test_an_extraction_nobody_waits_for_ends_its_own_run(
    claims: InMemoryClaims, claim: Claim
) -> None:
    """Else the run would wait for a Review for a year."""
    upload = Upload(claim_id=claim.id, id=UploadId(uuid.uuid7()))
    signals, metrics, clock = InMemoryReviewSignals(), InMemoryMetrics(), FixedClock()

    await RecordExtraction(
        claims=claims, extractor=Jobs(), signals=signals, metrics=metrics, clock=clock
    )(
        FinishedExtraction(
            upload=upload,
            results_key="extraction/x",
            redaction=None,
            task_token=token("t1"),
        )
    )
    await RecordFailedExtraction(
        claims=claims, signals=signals, metrics=metrics, clock=clock
    )(
        AbandonedExtraction(
            upload=upload, failure=ExtractionFailure.NOT_A_PDF, task_token=token("t2")
        )
    )

    assert signals.sent == [(claim.id, token("t1")), (claim.id, token("t2"))]
    assert (metrics.failed_extractions, metrics.failed_redactions) == (0, 0)


async def test_a_failed_extraction_leads_to_review_and_is_counted(
    claims: InMemoryClaims, claim: Claim
) -> None:
    """No Claim gets stuck in Extracting, whatever broke."""
    upload = upload_of(claim)
    await ReceiveUpload(claims=claims, clock=FixedClock())(_arrived(upload.key))
    metrics = InMemoryMetrics()
    record = RecordFailedExtraction(
        claims=claims,
        signals=InMemoryReviewSignals(),
        metrics=metrics,
        clock=FixedClock(),
    )

    await record(
        AbandonedExtraction(
            upload=upload,
            failure=ExtractionFailure.TOO_MANY_PAGES,
            task_token=token("t"),
        )
    )

    after = await claims.get(claim.id)
    assert (after.state, after.extraction_failure) == (
        ClaimState.AWAITING_REVIEW,
        ExtractionFailure.TOO_MANY_PAGES,
    )
    assert metrics.failed_extractions == 1


@pytest.mark.parametrize("has_copy", [True, False])
async def test_the_fields_reach_review_without_a_redacted_copy_too(
    claims: InMemoryClaims, claim: Claim, *, has_copy: bool
) -> None:
    """The Adjuster learns of it, and so do the operators."""
    upload = upload_of(claim)
    await ReceiveUpload(claims=claims, clock=FixedClock())(_arrived(upload.key))
    metrics = InMemoryMetrics()
    said = {FieldKey.PHONE: Reading(raw="2395550142", confidence=Decimal("0.9"))}

    await RecordExtraction(
        claims=claims,
        extractor=Jobs(said),
        signals=InMemoryReviewSignals(),
        metrics=metrics,
        clock=FixedClock(),
    )(
        FinishedExtraction(
            upload=upload,
            results_key="extraction/x",
            redaction=redaction(upload) if has_copy else None,
            task_token=token("t"),
        )
    )

    after = await claims.get(claim.id)
    assert after.state is ClaimState.AWAITING_REVIEW
    assert len(await claims.field_values(claim.id)) == len(FieldKey)
    assert after.has_redaction_failed is not has_copy
    assert metrics.failed_redactions == (0 if has_copy else 1)

"""From an uploaded Proof of Loss to its fields: one use case per pipeline step.

Nothing here waits: the state machine does, and calls these in between. They pass
each other ids and object keys only.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from claims_handling.domain import (
    Extraction,
    FailedExtraction,
    NotAPdfError,
    OverwrittenDocumentError,
    Receipt,
    TooManyPagesError,
    Upload,
    is_pdf,
    read_fields,
)

if TYPE_CHECKING:
    from claims_handling.application.ports import (
        Claims,
        Clock,
        Documents,
        Extractor,
        FinishedJob,
        IngestMetrics,
        PageCounter,
        ReviewSignals,
    )
    from claims_handling.domain import ExtractionFailure, Redaction


@dataclass(frozen=True, slots=True, kw_only=True)
class ArrivedDocument:
    """An object that landed in storage, and the pipeline run it started."""

    key: str
    version_id: str
    etag: str
    execution_arn: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ReceivedUpload:
    """Which upload an object is, and whether this run has to do something with it."""

    upload: Upload
    is_current: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ReceiveUpload:
    """The guard: one run per upload, and only for the upload a Claim waits for."""

    claims: Claims
    clock: Clock

    async def __call__(self, cmd: ArrivedDocument) -> ReceivedUpload:
        """Move the Claim from Opened to Extracting, for this run alone.

        Raises:
            UnknownDocumentKeyError: no grant ever named the object's key.
        """
        upload = Upload.from_key(cmd.key)
        is_current = await self.claims.receive(
            Receipt(
                upload=upload,
                version_id=cmd.version_id,
                etag=cmd.etag,
                execution_arn=cmd.execution_arn,
                received_at=self.clock.now(),
            )
        )
        return ReceivedUpload(upload=upload, is_current=is_current)


@dataclass(frozen=True, slots=True, kw_only=True)
class ExtractionRequest:
    """Read this version of the document; ``attempt`` counts from 0."""

    upload: Upload
    version_id: str
    attempt: int


@dataclass(frozen=True, slots=True, kw_only=True)
class StartedExtraction:
    """The job that reads a document, and how many pages it is paid for."""

    job_id: str
    pages: int


@dataclass(frozen=True, slots=True, kw_only=True)
class StartExtraction:
    """Check what was uploaded, then have it read. Every page read is paid for."""

    documents: Documents
    pages: PageCounter
    extractor: Extractor
    page_limit: int

    async def __call__(self, cmd: ExtractionRequest) -> StartedExtraction:
        """Start the extraction job.

        Raises:
            NotAPdfError: the bytes aren't a PDF anyone can open.
            TooManyPagesError: it is longer than a Proof of Loss.
            OverwrittenDocumentError: its grant was used again meanwhile, for a file
                nobody has checked.
        """
        upload = cmd.upload
        content = await self.documents.read(upload, version_id=cmd.version_id)
        pages = self.pages.count(content) if is_pdf(content) else None
        if pages is None:
            raise NotAPdfError(upload_id=upload.id)
        if pages > self.page_limit:
            raise TooManyPagesError(
                upload_id=upload.id, pages=pages, limit=self.page_limit
            )
        # The extractor gets a key and no version, so this comes last. A file that
        # overtakes it in the seconds until the job reads it is still possible.
        if await self.documents.newest_version(upload) != cmd.version_id:
            raise OverwrittenDocumentError(upload_id=upload.id)
        job_id = await self.extractor.start(upload, attempt=cmd.attempt)
        return StartedExtraction(job_id=job_id, pages=pages)


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckExtraction:
    """Ask once whether the job is done."""

    extractor: Extractor

    async def __call__(self, cmd: str) -> FinishedJob | None:
        """Return what came of it, or None while it is running."""
        return await self.extractor.check(cmd)


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishedExtraction:
    """An upload, where its results are, and what ends the run that waits for Review."""

    upload: Upload
    results_key: str
    # None when redacting failed.
    redaction: Redaction | None
    task_token: str = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordedExtraction:
    """Whether the Claim waits for its Review now.

    It doesn't when the upload was replaced meanwhile.
    """

    awaits_review: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordExtraction:
    """Give the Claim its fields, all at once."""

    claims: Claims
    extractor: Extractor
    signals: ReviewSignals
    metrics: IngestMetrics
    clock: Clock

    async def __call__(self, cmd: FinishedExtraction) -> RecordedExtraction:
        """Store every field and move the Claim to Awaiting Review.

        Again is harmless. An upload that was replaced meanwhile stores nothing, and
        its run is ended here, since no Review will.
        """
        readings = await self.extractor.read(cmd.results_key)
        waits = await self.claims.record(
            Extraction(
                upload=cmd.upload,
                fields=read_fields(readings),
                redaction=cmd.redaction,
                extracted_at=self.clock.now(),
            ),
            task_token=cmd.task_token,
        )
        if not waits:
            await self.signals.reviewed(cmd.upload.claim_id, task_token=cmd.task_token)
        elif cmd.redaction is None:
            self.metrics.redaction_failed()
        return RecordedExtraction(awaits_review=waits)


@dataclass(frozen=True, slots=True, kw_only=True)
class AbandonedExtraction:
    """An upload that nobody could read, and why."""

    upload: Upload
    failure: ExtractionFailure
    task_token: str = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordFailedExtraction:
    """Send a Claim to Review without fields: the Adjuster types what the paper says."""

    claims: Claims
    signals: ReviewSignals
    metrics: IngestMetrics
    clock: Clock

    async def __call__(self, cmd: AbandonedExtraction) -> RecordedExtraction:
        """Store why there are no fields and move the Claim to Awaiting Review.

        Again is harmless, as in ``RecordExtraction``.
        """
        waits = await self.claims.record(
            FailedExtraction(
                upload=cmd.upload, failure=cmd.failure, failed_at=self.clock.now()
            ),
            task_token=cmd.task_token,
        )
        if waits:
            self.metrics.extraction_failed()
        else:
            await self.signals.reviewed(cmd.upload.claim_id, task_token=cmd.task_token)
        return RecordedExtraction(awaits_review=waits)

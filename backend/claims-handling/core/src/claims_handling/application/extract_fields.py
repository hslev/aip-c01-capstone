"""From an uploaded Proof of Loss to its fields: one use case per pipeline step.

Nothing here waits: the state machine does, and calls these in between. They pass
each other ids and object keys only.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.domain import (
    Extraction,
    NotAPdfError,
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
        PageCounter,
    )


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
    """An upload and where its results are."""

    upload: Upload
    results_key: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordExtraction:
    """Give the Claim its fields, all at once."""

    claims: Claims
    extractor: Extractor
    clock: Clock

    async def __call__(self, cmd: FinishedExtraction) -> None:
        """Store every field and move the Claim to Awaiting Review.

        Again is harmless, and so is an upload that was replaced meanwhile: then
        nothing is stored.
        """
        readings = await self.extractor.read(cmd.results_key)
        await self.claims.record(
            Extraction(
                upload=cmd.upload,
                fields=read_fields(readings),
                extracted_at=self.clock.now(),
            )
        )

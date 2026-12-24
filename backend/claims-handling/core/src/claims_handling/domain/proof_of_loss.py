"""Proof of Loss: a document's upload, from the grant to its extracted fields."""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, override
from uuid import UUID

from claims_handling.domain.claim import ClaimId, UploadId
from claims_handling.domain.errors import Conflict, InvalidInput

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.domain.extracted_field import ExtractedField
    from claims_handling.domain.redaction import Redaction

_UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_KEY = re.compile(rf"claims/({_UUID})/proof-of-loss/({_UUID})\.pdf")
_PDF_MAGIC = b"%PDF-"


@dataclass(kw_only=True)
class UnknownDocumentKeyError(InvalidInput):
    """An object whose key no upload grant names."""

    @override
    def __str__(self) -> str:
        return "the object isn't an uploaded Proof of Loss"


@dataclass(kw_only=True)
class NotAPdfError(InvalidInput):
    """The upload says it is a PDF, but its bytes don't."""

    upload_id: UploadId

    @override
    def __str__(self) -> str:
        return f"upload {self.upload_id} is no readable PDF"


@dataclass(kw_only=True)
class TooManyPagesError(InvalidInput):
    """More pages than a Proof of Loss has; each one is paid for."""

    upload_id: UploadId
    pages: int
    limit: int

    @override
    def __str__(self) -> str:
        return f"upload {self.upload_id} has {self.pages} pages, over {self.limit}"


@dataclass(kw_only=True)
class OverwrittenDocumentError(Conflict):
    """Another file took the place of the one that arrived, under the same key."""

    upload_id: UploadId

    @override
    def __str__(self) -> str:
        return f"upload {self.upload_id} was overwritten"


@dataclass(kw_only=True)
class NotAProofOfLossError(InvalidInput):
    """A readable document, but of some other kind."""

    @override
    def __str__(self) -> str:
        return "the document isn't a Proof of Loss"


@dataclass(kw_only=True)
class NotAcceptingUploadsError(Conflict):
    """The Claim's document is being read or was reviewed, so it stays."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"Claim {self.claim_id} takes no Proof of Loss now"


@dataclass(frozen=True, slots=True, kw_only=True)
class Upload:
    """One upload of a Proof of Loss: whose Claim, and which try."""

    claim_id: ClaimId
    id: UploadId

    @property
    def key(self) -> str:
        """The one object key its grant accepts."""
        return f"claims/{self.claim_id}/proof-of-loss/{self.id}.pdf"

    @property
    def redacted_key(self) -> str:
        """The object key of its Redacted Copy."""
        return f"redacted/{self.claim_id}/{self.id}.txt"

    @classmethod
    def from_key(cls, key: str) -> Upload:
        """Read back which upload an object is.

        Raises:
            UnknownDocumentKeyError: no grant ever named that key.
        """
        if (match := _KEY.fullmatch(key)) is None:
            raise UnknownDocumentKeyError
        return cls(claim_id=ClaimId(UUID(match[1])), id=UploadId(UUID(match[2])))


@dataclass(frozen=True, slots=True, kw_only=True)
class Replacement:
    """The upload that counts from now on, instead of any before it."""

    upload: Upload
    at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Receipt:
    """A document that arrived, and the pipeline run that found it."""

    upload: Upload
    # Which bytes: the key alone would also name a later upload to it.
    version_id: str
    etag: str
    # Tells that run's own retry from another run started by the same event.
    execution_arn: str
    received_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Extraction:
    """Every field read from one upload."""

    upload: Upload
    fields: tuple[ExtractedField, ...]
    # None when redacting failed, which keeps nobody from the fields.
    redaction: Redaction | None
    extracted_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class FailedExtraction:
    """An upload that nothing could be read from."""

    upload: Upload
    # The name of the error, for the log and ``ExtractionFailure``.
    error: str
    failed_at: datetime


class ExtractionFailure(StrEnum):
    """Why a Claim has no fields, as far as its Adjuster can do something about it."""

    NOT_A_PDF = "not_a_pdf"
    TOO_MANY_PAGES = "too_many_pages"
    NOT_A_PROOF_OF_LOSS = "not_a_proof_of_loss"
    # Ours to look into; the document may be fine.
    FAILED = "failed"

    @classmethod
    def of(cls, error: str) -> ExtractionFailure:
        """What the error of that name means to an Adjuster."""
        return _FAILURES.get(error, cls.FAILED)


_FAILURES = {
    NotAPdfError.__name__: ExtractionFailure.NOT_A_PDF,
    TooManyPagesError.__name__: ExtractionFailure.TOO_MANY_PAGES,
    NotAProofOfLossError.__name__: ExtractionFailure.NOT_A_PROOF_OF_LOSS,
}


def is_pdf(content: bytes) -> bool:
    """Whether the bytes begin as a PDF does, whatever the upload called itself."""
    return content.startswith(_PDF_MAGIC)

"""The files of a Claim: uploading, reading, showing and deleting them."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, override

from claims_handling.domain import NotFound, Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from claims_handling.domain import (
        ClaimId,
        Upload,
        UploadId,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class UploadGrant:
    """Permission to upload one document, for the browser to use without us."""

    upload_id: UploadId
    url: str
    # The form fields to send before the file, exactly as they are.
    fields: Mapping[str, str]
    expires_at: datetime


class UploadGrants(Protocol):
    """Whoever hands out permissions to upload."""

    async def grant(self, upload: Upload, *, now: datetime) -> UploadGrant:
        """Allow one PDF of at most 10 MB under the upload's own key, for 15 minutes.

        Granting again is harmless: it is the same key.

        Raises:
            DocumentsUnavailableError: try again in seconds.
            DocumentsFailedError: trying again won't help.
        """
        ...


@dataclass(kw_only=True)
class DocumentNotFoundError(NotFound):
    """That version of the document is gone."""

    upload_id: UploadId

    @override
    def __str__(self) -> str:
        return f"upload {self.upload_id} isn't stored"


@dataclass(kw_only=True)
class DocumentsUnavailableError(Unavailable):
    """Storage can't answer now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class DocumentsFailedError(UpstreamFailed):
    """Storage refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class Documents(Protocol):
    """The uploaded documents."""

    async def read(self, upload: Upload, *, version_id: str) -> bytes:
        """The bytes of exactly that version, not of a later upload to its key.

        Raises:
            DocumentNotFoundError: it isn't there.
            DocumentsUnavailableError: try again in seconds.
            DocumentsFailedError: trying again won't help.
        """
        ...

    async def newest_version(self, upload: Upload) -> str:
        """Which version whoever names only the upload's key gets now.

        Raises:
            DocumentNotFoundError: there is none.
            DocumentsUnavailableError: try again in seconds.
            DocumentsFailedError: trying again won't help.
        """
        ...


class ClaimFiles(Protocol):
    """Everything stored for a Claim outside its rows."""

    async def delete(self, claim_id: ClaimId) -> None:
        """Delete every version of its documents, extractions and redacted copies.

        Safe to repeat.

        Raises:
            DocumentsUnavailableError: try again in seconds; some may be gone.
            DocumentsFailedError: at least one file is still there.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class DocumentLink:
    """Permission to read one document, for the browser to use without us."""

    url: str = field(repr=False)
    expires_at: datetime


class DocumentLinks(Protocol):
    """Whoever hands out permissions to read a document."""

    async def link(
        self, upload: Upload, *, version_id: str, now: datetime
    ) -> DocumentLink:
        """Allow reading that version of the upload for five minutes.

        Doesn't look whether the document is there.

        Raises:
            DocumentsUnavailableError: try again in seconds.
            DocumentsFailedError: trying again won't help.
        """
        ...

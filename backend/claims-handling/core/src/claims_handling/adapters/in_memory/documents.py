"""Links to documents that lead nowhere."""

from datetime import timedelta
from typing import TYPE_CHECKING

from claims_handling.application import (
    DocumentLink,
)

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.domain import (
        Upload,
    )


class InMemoryDocumentLinks:
    """Implements ``DocumentLinks`` with addresses nobody can open."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        """Fail every link with ``failure``, if there is one."""
        self.failure = failure

    async def link(
        self, upload: Upload, *, version_id: str, now: datetime
    ) -> DocumentLink:
        """Name the upload and its version in the address."""
        if self.failure is not None:
            raise self.failure
        return DocumentLink(
            url=f"https://intake.invalid/{upload.key}?versionId={version_id}",
            expires_at=now + timedelta(minutes=5),
        )

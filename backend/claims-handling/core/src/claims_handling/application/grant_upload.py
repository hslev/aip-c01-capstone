"""Granting the upload a Claim is waiting for."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from claims_handling.application.ports import Clock, UploadGrant, UploadGrants
    from claims_handling.domain import Upload


@dataclass(frozen=True, slots=True, kw_only=True)
class GrantUpload:
    """Let the browser upload a document straight to storage.

    A grant is never stored: it is a secret with a short life, and a repeated
    request needs one that still works.
    """

    grants: UploadGrants
    clock: Clock

    async def __call__(self, cmd: Upload) -> UploadGrant:
        """Return a grant for that upload, good from now."""
        return await self.grants.grant(cmd, now=self.clock.now())

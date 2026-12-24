"""Macie over plain boto3: sync client inside, async port outside (#23)."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

from cost_guard.application import UpstreamError

if TYPE_CHECKING:
    from types_boto3_macie2 import Macie2Client
    from types_boto3_macie2.literals import MacieStatusType

# Macie answers with the same AccessDeniedException when it isn't enabled and
# when we lack the right to ask, so only the message tells them apart.
_NOT_ENABLED = "Macie is not enabled"


@dataclass(frozen=True, slots=True, kw_only=True)
class MacieSession:
    """Implements ``SensitiveDataDiscovery`` for this account and AWS Region."""

    client: Macie2Client
    limit: asyncio.Semaphore

    async def pause(self) -> None:
        """Suspend Macie, unless the account has none.

        Raises:
            UpstreamError: Macie refused or failed the call.
        """
        await self._set("PAUSED")

    async def resume(self) -> None:
        """Turn Macie back on, unless the account never had it.

        Raises:
            UpstreamError: Macie refused or failed the call.
        """
        await self._set("ENABLED")

    async def _set(self, status: MacieStatusType) -> None:
        async with self.limit:
            try:
                await asyncio.to_thread(self.client.update_macie_session, status=status)
            except (ClientError, BotoCoreError) as exc:
                if isinstance(exc, ClientError) and _is_not_enabled(exc):
                    return
                raise UpstreamError(
                    dependency="macie", operation="UpdateMacieSession"
                ) from exc


def _is_not_enabled(exc: ClientError) -> bool:
    error = exc.response.get("Error", {})
    return error.get("Code") == "AccessDeniedException" and _NOT_ENABLED in error.get(
        "Message", ""
    )

"""Calls to Bedrock that need our database, which pauses when nobody uses it.

Bedrock never wakes it in time by itself: the call fails. So we wake it first, and
ask again when it paused in between.
"""

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

from capstone_platform.data_api import (
    DataApiError,
    DatabaseResumingError,
    DatabaseUnavailableError,
)
from claims_handling.adapters.aws_errors import code_of, translated

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Generator

    from capstone_platform.data_api import SqlExecutor
    from claims_handling.application import Unavailable, UpstreamFailed

BEDROCK = "bedrock"
_AURORA = "aurora"
# Bedrock has no error code of its own for this. AWS documents neither the code nor
# the words; both are from field reports, and the `cloud` tests check them.
_RESUMING = "resuming after being auto-paused"


@dataclass(frozen=True, slots=True, kw_only=True)
class Patience:
    """How long to wait for a paused database, and how often to ask."""

    timeout_s: float = 60
    pause_s: float = 2


async def once_awake[Answer](
    database: SqlExecutor,
    call: Callable[[], Answer],
    *,
    patience: Patience,
    busy: Collection[str] = (),
) -> tuple[Answer, float]:
    """Do the blocking ``call`` with the database awake; also say how long it slept.

    ``busy`` are the error codes of ``call`` that a wait cures too.

    Raises:
        DatabaseResumingError: still waking when ``patience`` ended.
        DataApiError: the database failed for another reason.
        ClientError: Bedrock refused the call, or was still busy.
        BotoCoreError: Bedrock gave no answer.
    """
    loop = asyncio.get_running_loop()
    started = loop.time()
    waited_s = 0.0
    while True:
        try:
            await database.execute("SELECT 1")
            return await asyncio.to_thread(_checked, call), waited_s
        except (DatabaseResumingError, ClientError) as error:
            if isinstance(error, ClientError) and code_of(error) not in busy:
                raise
            if loop.time() - started + patience.pause_s > patience.timeout_s:
                raise
            await asyncio.sleep(patience.pause_s)
            waited_s = loop.time() - started


def _checked[Answer](call: Callable[[], Answer]) -> Answer:
    try:
        return call()
    except ClientError as error:
        if _RESUMING in error.response["Error"].get("Message", ""):
            raise DatabaseResumingError(operation=error.operation_name) from error
        raise


@contextmanager
def failures_as(
    *, unavailable: type[Unavailable], failed: type[UpstreamFailed]
) -> Generator[None]:
    """Turn what ``once_awake`` raises into a port's two errors.

    Raises:
        Unavailable: the same call may work later.
        UpstreamFailed: it won't.
    """
    try:
        with translated(BEDROCK, unavailable=unavailable, failed=failed):
            yield
    except (DatabaseResumingError, DatabaseUnavailableError) as error:
        raise unavailable(dependency=_AURORA) from error
    except DataApiError as error:
        raise failed(dependency=_AURORA) from error

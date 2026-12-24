"""Pipeline runs that are only written down."""

from typing import TYPE_CHECKING

from claims_handling.application import (
    ReviewSignalFailedError,
)

if TYPE_CHECKING:
    from claims_handling.domain import (
        ClaimId,
    )


class InMemoryReviewSignals:
    """Implements ``ReviewSignals`` for runs that wait with the tokens it is given."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        """Fail every signal with ``failure``, if there is one."""
        self.failure = failure
        self.sent: list[tuple[ClaimId, str]] = []
        self.superseded_runs: list[tuple[ClaimId, str]] = []

    async def reviewed(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Remember who was told; a token works once."""
        self._use(task_token)
        self.sent.append((claim_id, task_token))

    async def superseded(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Remember whose run ended; a token works once."""
        self._use(task_token)
        self.superseded_runs.append((claim_id, task_token))

    def _use(self, task_token: str) -> None:
        if self.failure is not None:
            raise self.failure
        if any(used == task_token for _, used in self.sent + self.superseded_runs):
            raise ReviewSignalFailedError(dependency="memory")


class InMemoryPipelineRuns:
    """Implements ``PipelineRuns`` and shows which were stopped."""

    def __init__(self) -> None:
        """Stop whatever is asked, until a test sets ``failure``."""
        self.failure: Exception | None = None
        self.stopped: list[str] = []

    async def stop(self, execution_arn: str) -> None:
        """Remember it."""
        if self.failure is not None:
            raise self.failure
        self.stopped.append(execution_arn)

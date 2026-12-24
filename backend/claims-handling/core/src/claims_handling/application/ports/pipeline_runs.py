"""The pipeline runs that wait for a Review, or have to be stopped."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

from claims_handling.domain import Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from claims_handling.domain import (
        ClaimId,
    )


@dataclass(kw_only=True)
class ReviewSignalUnavailableError(Unavailable):
    """The pipeline can't be told now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ReviewSignalFailedError(UpstreamFailed):
    """The pipeline refused the signal: no run waits for that token any more."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} refused the signal"


class ReviewSignals(Protocol):
    """The pipeline runs that wait for a Review."""

    async def reviewed(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Let the run that holds the token go on. A token works once.

        Raises:
            ReviewSignalUnavailableError: try again in seconds.
            ReviewSignalFailedError: trying again won't help.
        """
        ...

    async def superseded(self, claim_id: ClaimId, *, task_token: str) -> None:
        """End the run that holds the token: another document took its place.

        Raises:
            ReviewSignalUnavailableError: try again in seconds.
            ReviewSignalFailedError: trying again won't help.
        """
        ...


@dataclass(kw_only=True)
class PipelineRunsUnavailableError(Unavailable):
    """The pipeline can't stop a run now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class PipelineRunsFailedError(UpstreamFailed):
    """The pipeline refused to stop a run."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class PipelineRuns(Protocol):
    """The runs of the document pipeline, by the name they were received under."""

    async def stop(self, execution_arn: str) -> None:
        """End a run for good, wherever it is. Safe to repeat, and for one long over.

        Raises:
            PipelineRunsUnavailableError: try again in seconds.
            PipelineRunsFailedError: trying again won't help.
        """
        ...

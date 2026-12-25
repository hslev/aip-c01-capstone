"""Reading the fields out of a document."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

from claims_handling.domain import Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from collections.abc import Mapping

    from claims_handling.domain import (
        FieldKey,
        Reading,
        Upload,
    )


class PageCounter(Protocol):
    """Whoever can open a PDF."""

    def count(self, pdf: bytes) -> int | None:
        """How many pages it has, or None when it is broken or locked."""
        ...


@dataclass(kw_only=True)
class ExtractorUnavailableError(Unavailable):
    """The extractor is busy, or down for now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ExtractionInterruptedError(Unavailable):
    """The job died of a fault of the extractor's own; a new job may work."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} gave the job up"


@dataclass(kw_only=True)
class ExtractionRefusedError(UpstreamFailed):
    """The extractor won't read this document, however often it is asked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} refused the job"


@dataclass(kw_only=True)
class ExtractorFailedError(UpstreamFailed):
    """The extractor refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


@dataclass(kw_only=True)
class UnreadableResultsError(UpstreamFailed):
    """The results aren't in the shape the extractor documents."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} wrote results nobody can read"


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishedJob:
    """Where a job's results are, and how long it ran when the extractor says so."""

    results_key: str
    seconds: int | None


class Extractor(Protocol):
    """Reads the fields of a document, in a job of its own that takes minutes.

    Each method may also raise ``ExtractorUnavailableError`` (try again in seconds)
    or ``ExtractorFailedError``.
    """

    async def start(self, upload: Upload, *, attempt: int) -> str:
        """Start a job and return its id.

        One job per upload and attempt: starting it again returns the same job, so
        nothing is paid for twice.
        """
        ...

    async def check(self, job_id: str) -> FinishedJob | None:
        """What came of the job, or None while it is running.

        Raises:
            ExtractionInterruptedError: the job died; another attempt may work.
            ExtractionRefusedError: another attempt won't.
        """
        ...

    async def read(self, results_key: str) -> Mapping[FieldKey, Reading]:
        """What the document says, without the fields it doesn't have.

        Raises:
            NotAProofOfLossError: it is some other document.
            UnreadableResultsError: the results are malformed.
        """
        ...

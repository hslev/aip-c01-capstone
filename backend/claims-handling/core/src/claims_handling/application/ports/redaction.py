"""What making a Redacted Copy needs."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

from claims_handling.domain import Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from collections.abc import Mapping

    from claims_handling.domain import FieldKey, PiiSpan, Reading, Upload


class ExtractedTexts(Protocol):
    """What an extractor has read of each document: its fields and its whole text."""

    async def read(self, results_key: str) -> Mapping[FieldKey, Reading]:
        """What the document says, without the fields it doesn't have.

        Raises:
            NotAProofOfLossError: it is some other document.
            UnreadableResultsError: the results are malformed.
            ExtractorUnavailableError: try again in seconds.
            ExtractorFailedError: trying again won't help.
        """
        ...

    async def read_text(self, results_key: str) -> str:
        """Every page in order, with its lines; never empty.

        Raises:
            NotAProofOfLossError: it is some other document.
            UnreadableResultsError: the results are malformed, or have no text.
            ExtractorUnavailableError: try again in seconds.
            ExtractorFailedError: trying again won't help.
        """
        ...


@dataclass(kw_only=True)
class PiiDetectorUnavailableError(Unavailable):
    """The detector is busy, or down for now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class PiiDetectorFailedError(UpstreamFailed):
    """The detector refused the text, or its answer doesn't fit the text."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class PiiDetector(Protocol):
    """Finds personal details in a text. Every call is paid for."""

    async def detect(self, text: str) -> tuple[PiiSpan, ...]:
        """Where they are, in no particular order; they may overlap.

        Dates are among them, policy numbers aren't.

        Raises:
            PiiDetectorUnavailableError: try again in seconds.
            PiiDetectorFailedError: trying again won't help.
        """
        ...


class RedactedCopies(Protocol):
    """The Redacted Copies."""

    async def store(self, upload: Upload, text: str) -> str:
        """Store the upload's one copy and return its key. Again replaces it.

        Raises:
            DocumentsUnavailableError: try again in seconds.
            DocumentsFailedError: trying again won't help.
        """
        ...

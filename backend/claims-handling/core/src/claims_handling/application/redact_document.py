"""Making the Redacted Copy of a Proof of Loss that was read."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.domain import Redaction, find_read_values, mask_pii

if TYPE_CHECKING:
    from claims_handling.application.ports import (
        ExtractedTexts,
        PiiDetector,
        RedactedCopies,
    )
    from claims_handling.domain import Upload


@dataclass(frozen=True, slots=True, kw_only=True)
class RedactionRequest:
    """Command: whose document, and where the results of its extraction are."""

    upload: Upload
    results_key: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RedactDocument:
    """Mask a document's text and store that. One paid call per document."""

    texts: ExtractedTexts
    detector: PiiDetector
    copies: RedactedCopies

    async def __call__(self, cmd: RedactionRequest) -> Redaction:
        """Return where the Redacted Copy is, with counts and never a value.

        Storing it comes last, so whatever fails before leaves none. Again is
        harmless, but paid for again.

        Raises:
            NotAProofOfLossError: it is some other document; nothing was paid.
        """
        readings = await self.texts.read(cmd.results_key)
        text = await self.texts.read_text(cmd.results_key)
        # Each finds what the other overlooks.
        found = (
            *await self.detector.detect(text),
            *find_read_values(text, readings),
        )
        redacted = mask_pii(text, found)
        key = await self.copies.store(cmd.upload, redacted.text)
        return Redaction(key=key, counts=redacted.counts)

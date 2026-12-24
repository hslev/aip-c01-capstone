"""From the results of an extraction to a Redacted Copy, or to none."""

import uuid

import pytest

from claims_handling.application import (
    DocumentsUnavailableError,
    PiiDetectorFailedError,
    RedactDocument,
    RedactionRequest,
)
from claims_handling.domain import (
    ClaimId,
    NotAProofOfLossError,
    PiiSpan,
    Redaction,
    Upload,
    UploadId,
)

TEXT = "Leslie Guerrero, PN38311873, lost it all on 09/26/2024."


class Document:
    """Implements ``ExtractedTexts`` with one document."""

    def __init__(self, text: str = "", *, failure: Exception | None = None) -> None:
        """Say ``text``, or fail with ``failure``."""
        self.text = text
        self.failure = failure

    async def read_text(self, results_key: str) -> str:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """The text, whatever the results."""
        if self.failure is not None:
            raise self.failure
        return self.text


class Detector:
    """Implements ``PiiDetector`` for the values it is told, by kind."""

    def __init__(
        self, values: dict[str, str] | None = None, *, failure: Exception | None = None
    ) -> None:
        """Know ``values``, or fail with ``failure``; count the calls."""
        self.values = {} if values is None else values
        self.failure = failure
        self.calls = 0

    async def detect(self, text: str) -> tuple[PiiSpan, ...]:
        """Where each value stands first."""
        self.calls += 1
        if self.failure is not None:
            raise self.failure
        return tuple(
            PiiSpan(
                kind=kind, start=text.index(value), end=text.index(value) + len(value)
            )
            for value, kind in self.values.items()
        )


class Copies:
    """Implements ``RedactedCopies`` in memory."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        """Fail with ``failure``, if there is one."""
        self.failure = failure
        self.stored: dict[str, str] = {}

    async def store(self, upload: Upload, text: str) -> str:
        """Keep it under the upload's own key."""
        if self.failure is not None:
            raise self.failure
        self.stored[upload.redacted_key] = text
        return upload.redacted_key


@pytest.fixture
def upload() -> Upload:
    """Some upload."""
    return Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))


async def test_the_redacted_copy_is_stored_and_only_counts_come_back(
    upload: Upload,
) -> None:
    """What comes back is kept in the run's history and in the database."""
    detector = Detector({"Leslie Guerrero": "NAME", "09/26/2024": "DATE_TIME"})
    copies = Copies()
    redact = RedactDocument(
        texts=Document(TEXT), detector=detector, copies=copies
    )

    result = await redact(RedactionRequest(upload=upload, results_key="extraction/x"))

    assert result == Redaction(
        key=upload.redacted_key, counts={"NAME": 1, "POLICY_NUMBER": 1}
    )
    assert copies.stored == {
        upload.redacted_key: "[NAME], [POLICY_NUMBER], lost it all on 09/26/2024."
    }
    # Each call is paid for.
    assert detector.calls == 1


async def test_no_copy_is_left_when_the_details_could_not_be_found(
    upload: Upload,
) -> None:
    """A copy that nobody checked would look like a redacted one."""
    copies = Copies()
    redact = RedactDocument(
        texts=Document(TEXT),
        detector=Detector(
            failure=PiiDetectorFailedError(dependency="memory")
        ),
        copies=copies,
    )

    with pytest.raises(PiiDetectorFailedError):
        await redact(RedactionRequest(upload=upload, results_key="extraction/x"))

    assert copies.stored == {}


async def test_nothing_is_paid_for_a_document_without_a_text(upload: Upload) -> None:
    """Something else than a Proof of Loss: its fields fail to be read next."""
    detector = Detector()
    redact = RedactDocument(
        texts=Document(failure=NotAProofOfLossError()),
        detector=detector,
        copies=Copies(),
    )

    with pytest.raises(NotAProofOfLossError):
        await redact(RedactionRequest(upload=upload, results_key="extraction/x"))

    assert detector.calls == 0


async def test_storage_that_is_down_for_now_says_so(upload: Upload) -> None:
    """The state machine tries again for this category only."""
    redact = RedactDocument(
        texts=Document(TEXT),
        detector=Detector(),
        copies=Copies(
            failure=DocumentsUnavailableError(dependency="memory")
        ),
    )

    with pytest.raises(DocumentsUnavailableError):
        await redact(RedactionRequest(upload=upload, results_key="extraction/x"))

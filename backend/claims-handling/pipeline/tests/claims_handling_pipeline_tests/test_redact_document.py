"""What the redaction step leaves in the run's history and in the logs."""

import json
import uuid
from typing import TYPE_CHECKING, Any, cast

import pytest

from capstone_platform import HandlerRunner
from claims_handling.application import (
    ClaimId,
    PiiDetectorFailedError,
    RedactDocument,
    Upload,
    UploadId,
)
from claims_handling.domain import FieldKey, PiiSpan, Reading
from claims_handling_pipeline.redact_document import redact_document
from claims_handling_pipeline.task import TaskHandler

if TYPE_CHECKING:
    import io
    from collections.abc import Iterator

    from claims_handling_pipeline.compose import UseCases


class Document:
    """Implements all three ports for one document about Ann Lee."""

    def __init__(self, *, is_detector_up: bool = True) -> None:
        """Nothing is stored yet."""
        self.is_detector_up = is_detector_up
        self.stored: str | None = None

    async def read(self, results_key: str) -> dict[FieldKey, Reading]:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """None of her details were read as a field."""
        return {}

    async def read_text(self, results_key: str) -> str:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """The whole text."""
        return "Ann Lee, policy PN38311873"

    async def detect(self, text: str) -> tuple[PiiSpan, ...]:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """Her name."""
        if not self.is_detector_up:
            raise PiiDetectorFailedError(dependency="comprehend")
        return (PiiSpan(kind="NAME", start=0, end=7),)

    async def store(self, upload: Upload, text: str) -> str:
        """Keep it."""
        self.stored = text
        return upload.redacted_key


class Wired:
    """The only use case this step has a right to use."""

    def __init__(self, document: Document) -> None:
        """Every port is the document."""
        self.redact_document = RedactDocument(
            texts=document, detector=document, copies=document
        )


@pytest.fixture
def runner() -> Iterator[HandlerRunner]:
    """One event loop."""
    runner = HandlerRunner(max_workers=1)
    yield runner
    runner.close()


def _run(document: Document, runner: HandlerRunner) -> tuple[Upload, dict[str, Any]]:
    upload = Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))
    use_cases = cast("UseCases", Wired(document))
    step = TaskHandler("step", redact_document, build=lambda: (use_cases, runner))
    event = {
        "claim_id": str(upload.claim_id),
        "upload_id": str(upload.id),
        "results_key": "extraction/x",
    }
    return upload, step(event, None)


def test_the_step_returns_a_key_and_counts_only(
    runner: HandlerRunner, logs: io.StringIO
) -> None:
    """The history keeps it for 90 days, and Aurora for as long as the Claim."""
    document = Document()

    upload, result = _run(document, runner)

    assert result == {
        "redaction": {
            "key": f"redacted/{upload.claim_id}/{upload.id}.txt",
            "counts": {"NAME": 1, "POLICY_NUMBER": 1},
        }
    }
    json.dumps(result)
    assert document.stored == "[NAME], policy [POLICY_NUMBER]"
    printed = logs.getvalue()
    assert "Ann" not in printed
    assert "38311873" not in printed


def test_a_failure_stores_nothing_and_quotes_nothing(
    runner: HandlerRunner, logs: io.StringIO
) -> None:
    """A half-masked text would be worse than none."""
    document = Document(is_detector_up=False)

    with pytest.raises(Exception, match="PiiDetectorFailedError") as caught:
        _run(document, runner)

    assert document.stored is None
    printed = logs.getvalue() + str(caught.value)
    assert "step failed" in printed
    assert "Ann" not in printed

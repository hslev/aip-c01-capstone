"""What the pipeline does between an upload and the next poll."""

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from claims_handling.domain import (
    ClaimId,
    Extraction,
    FailedExtraction,
    FieldKey,
    Reading,
    Receipt,
    Redaction,
    Upload,
    UploadId,
    read_fields,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from claims_handling.application import Claims
    from claims_handling.domain import ExtractionFailure

# A credential: whoever has it can end the run.
TASK_TOKEN = "planted-task-token"  # noqa: S105 -- of no run at all (expires 2027-12-31)


def let_extraction_finish(
    claims: Claims,
    opened: Mapping[str, Any],
    readings: dict[str, Reading],
    *,
    is_redacted: bool = True,
) -> None:
    """Record ``readings`` as what the document of ``opened`` says."""
    upload = _upload_of(opened)
    redaction = Redaction(key=upload.redacted_key, counts={"NAME": 1})
    fields = read_fields({FieldKey(key): read for key, read in readings.items()})
    _record(
        claims,
        Extraction(
            upload=upload,
            fields=fields,
            redaction=redaction if is_redacted else None,
            extracted_at=datetime.now(UTC),
        ),
    )


def let_extraction_fail(
    claims: Claims, opened: Mapping[str, Any], *, failure: ExtractionFailure
) -> None:
    """Record that nobody could read it."""
    _record(
        claims,
        FailedExtraction(
            upload=_upload_of(opened), failure=failure, failed_at=datetime.now(UTC)
        ),
    )


def _upload_of(opened: Mapping[str, Any]) -> Upload:
    return Upload(
        claim_id=ClaimId(UUID(opened["claim_id"])),
        id=UploadId(UUID(opened["upload"]["upload_id"])),
    )


def _record(claims: Claims, outcome: Extraction | FailedExtraction) -> None:
    receipt = Receipt(
        upload=outcome.upload,
        version_id="v",
        etag="e",
        execution_arn="run",
        received_at=datetime.now(UTC),
    )

    async def run() -> None:
        assert await claims.receive(receipt)
        assert await claims.record(outcome, task_token=TASK_TOKEN)

    asyncio.run(run())

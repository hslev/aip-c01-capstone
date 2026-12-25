"""Makes the Redacted Copy of the document that was just read."""

from typing import TYPE_CHECKING

from claims_handling.application import RedactionRequest
from claims_handling_pipeline.task import TaskHandler, upload_in

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload


async def redact_document(use_cases: UseCases, event: Payload) -> dict[str, object]:
    """Say where the copy is; the run's history keeps this, so never a value."""
    redaction = await use_cases.redact_document(
        RedactionRequest(upload=upload_in(event), results_key=event["results_key"])
    )
    return {"redaction": {"key": redaction.key, "counts": dict(redaction.counts)}}


handler = TaskHandler("redact_document", redact_document)

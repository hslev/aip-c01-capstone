"""Checks the document and starts its extraction job."""

from typing import TYPE_CHECKING

from claims_handling.application import ExtractionRequest
from claims_handling_pipeline.task import TaskHandler, upload_in

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload


async def _start_extraction(use_cases: UseCases, event: Payload) -> dict[str, object]:
    job_id = await use_cases.start_extraction(
        ExtractionRequest(
            upload=upload_in(event),
            version_id=event["version_id"],
            attempt=int(event["attempt"]),
        )
    )
    return {"job_id": job_id}


handler = TaskHandler("start_extraction", _start_extraction)

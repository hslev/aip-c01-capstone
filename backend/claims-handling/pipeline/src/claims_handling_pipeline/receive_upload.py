"""The guard, the pipeline's first step."""

from typing import TYPE_CHECKING

from claims_handling.application import ArrivedDocument
from claims_handling_pipeline.task import TaskHandler

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload


async def _receive_upload(use_cases: UseCases, event: Payload) -> dict[str, object]:
    received = await use_cases.receive_upload(
        ArrivedDocument(
            key=event["key"],
            version_id=event["version_id"],
            etag=event["etag"],
            execution_arn=event["execution_arn"],
        )
    )
    return {
        "claim_id": str(received.upload.claim_id),
        "upload_id": str(received.upload.id),
        "is_current": received.is_current,
    }


handler = TaskHandler("receive_upload", _receive_upload)

"""The guard, the pipeline's first step."""

from typing import TYPE_CHECKING

from capstone_platform.tracing import annotate
from claims_handling.adapters import Metric
from claims_handling.application import ArrivedDocument, Upload
from claims_handling_pipeline.task import TaskHandler
from claims_handling_pipeline.telemetry import metrics

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload


async def receive_upload(use_cases: UseCases, event: Payload) -> dict[str, object]:
    """Name the upload, and say whether this run has to do something with it."""
    # Before anything can fail: a failed run is the one someone looks for.
    named = Upload.from_key(event["key"])
    annotate(claim_id=named.claim_id, upload_id=named.id)
    received = await use_cases.receive_upload(
        ArrivedDocument(
            key=event["key"],
            version_id=event["version_id"],
            etag=event["etag"],
            execution_arn=event["execution_arn"],
        )
    )
    if received.is_current:
        await use_cases.announce_state(received.upload.claim_id)
    else:
        metrics.count(Metric.STALE_RUNS)
    return {
        "claim_id": str(received.upload.claim_id),
        "upload_id": str(received.upload.id),
        "is_current": received.is_current,
    }


handler = TaskHandler("receive_upload", receive_upload)

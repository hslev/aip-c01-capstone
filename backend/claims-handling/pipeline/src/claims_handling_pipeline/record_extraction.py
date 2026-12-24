"""Stores the fields and moves the Claim to Awaiting Review."""

from typing import TYPE_CHECKING

from claims_handling.application import FinishedExtraction
from claims_handling_pipeline.task import TaskHandler, upload_in

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload


async def _record_extraction(use_cases: UseCases, event: Payload) -> dict[str, object]:
    await use_cases.record_extraction(
        FinishedExtraction(upload=upload_in(event), results_key=event["results_key"])
    )
    return {}


handler = TaskHandler("record_extraction", _record_extraction)

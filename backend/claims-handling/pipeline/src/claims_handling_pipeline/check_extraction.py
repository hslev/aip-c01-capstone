"""Asks once whether the extraction job is done."""

from typing import TYPE_CHECKING

from claims_handling_pipeline.task import TaskHandler

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload


async def _check_extraction(use_cases: UseCases, event: Payload) -> dict[str, object]:
    return {"results_key": await use_cases.check_extraction(event["job_id"])}


handler = TaskHandler("check_extraction", _check_extraction)

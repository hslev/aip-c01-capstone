"""Asks once whether the extraction job is done."""

from typing import TYPE_CHECKING

from claims_handling.adapters import Metric
from claims_handling_pipeline.task import TaskHandler
from claims_handling_pipeline.telemetry import metrics

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload


async def check_extraction(use_cases: UseCases, event: Payload) -> dict[str, object]:
    """Give the key of the job's results, or None while it runs."""
    finished = await use_cases.check_extraction(event["job_id"])
    if finished is None:
        return {"results_key": None}
    # A redriven run keeps the definition it started with, which may be from before
    # the state machine passed the pages on.
    metrics.count(Metric.PAGES_EXTRACTED, int(event.get("pages", 0)))
    if finished.seconds is not None:
        metrics.seconds(Metric.EXTRACTION_SECONDS, finished.seconds)
    return {"results_key": finished.results_key}


handler = TaskHandler("check_extraction", check_extraction)

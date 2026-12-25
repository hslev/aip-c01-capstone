"""Moves the Claim to Awaiting Review, with its fields or with why there are none.

The state machine then waits until somebody uses the task token this step was given.
"""

import json
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.application import (
    AbandonedExtraction,
    FinishedExtraction,
    Redaction,
    failure_named,
)
from claims_handling_pipeline.task import TaskHandler, upload_in

if TYPE_CHECKING:
    from claims_handling.application import ExtractionFailure
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload

_log = logging.getLogger(__name__)
_NAME = re.compile(r"[A-Za-z][A-Za-z.]{0,99}")


async def record_extraction(use_cases: UseCases, event: Payload) -> dict[str, object]:
    """Take the results, or why there are none."""
    upload, task_token = upload_in(event), event["task_token"]
    if "failure" in event:
        caught = Caught.read(event["failure"])
        # The Claim keeps what it means, so the name itself is only here.
        _log.warning(
            "extraction failed",
            extra={"claim_id": str(upload.claim_id), "error_leaf": caught.name},
        )
        recorded = await use_cases.record_failed_extraction(
            AbandonedExtraction(
                upload=upload, failure=caught.failure, task_token=task_token
            )
        )
    else:
        recorded = await use_cases.record_extraction(
            FinishedExtraction(
                upload=upload,
                results_key=event["results_key"],
                redaction=_redaction(event),
                task_token=task_token,
            )
        )
    if recorded.awaits_review:
        await use_cases.announce_state(upload.claim_id)
    return {}


def _redaction(event: Payload) -> Redaction | None:
    # Missing in a run that started before there was a redaction step.
    redaction = event.get("redaction")
    if redaction is None:
        return None
    return Redaction(key=redaction["key"], counts=redaction["counts"])


@dataclass(frozen=True, slots=True, kw_only=True)
class Caught:
    """What Step Functions caught, by the most telling name in it."""

    name: str

    @property
    def failure(self) -> ExtractionFailure:
        """What it means to the Adjuster."""
        return failure_named(self.name)

    @classmethod
    def read(cls, failure: Payload) -> Caught:
        """Find the name.

        A step of ours fails as its category, with the leaf's name as the message
        (``task_error``). What Lambda or Step Functions raise has only a name; its
        text is left out, because nobody can say what is in it.
        """
        error, cause = str(failure["error"]), str(failure["cause"])
        try:
            message = json.loads(cause)["errorMessage"]
        except ValueError, LookupError, TypeError:
            message = cause
        names = (
            name
            for name in (message, error)
            if isinstance(name, str) and _NAME.fullmatch(name)
        )
        return cls(name=next(names, "Unknown"))


handler = TaskHandler("record_extraction", record_extraction)

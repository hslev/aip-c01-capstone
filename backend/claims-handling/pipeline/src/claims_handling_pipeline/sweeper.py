"""The sweeper, which a daily schedule runs: test users' old Claims go."""

import logging
from typing import TYPE_CHECKING

from claims_handling_pipeline.task import TaskHandler

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload

_log = logging.getLogger(__name__)


async def _sweep(use_cases: UseCases, _event: Payload) -> dict[str, object]:
    # Nobody is waiting, and at night the cluster is nearly always paused.
    await use_cases.wake_database()
    removed = await use_cases.sweep_test_claims()
    for claim_id in removed:
        _log.info("test claim removed", extra={"claim_id": str(claim_id)})
    return {"removed": len(removed)}


handler = TaskHandler("sweeper", _sweep)

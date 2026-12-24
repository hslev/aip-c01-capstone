"""The sweeper: test users' old Claims go every day, and one's on demand.

The schedule sends an event of its own. An Eval Run sends ``{"owner": <username>}``,
which removes that test user's Claims whatever their age.
"""

import logging
from typing import TYPE_CHECKING

from claims_handling.application import SweepRequest
from claims_handling_pipeline.task import TaskHandler

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import UseCases
    from claims_handling_pipeline.task import Payload

_log = logging.getLogger(__name__)


async def _sweep(use_cases: UseCases, event: Payload) -> dict[str, object]:
    # Nobody is waiting, and at night the cluster is nearly always paused.
    await use_cases.wake_database()
    swept = await use_cases.sweep_test_claims(SweepRequest(owner=event.get("owner")))
    for claim_id in swept.claim_ids:
        _log.info("test claim removed", extra={"claim_id": str(claim_id)})
    return {"removed": len(swept.claim_ids)}


handler = TaskHandler("sweeper", _sweep)

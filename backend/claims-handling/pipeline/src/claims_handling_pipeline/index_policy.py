"""Puts the Policy's passages in the search index; a deploy runs it when they change.

It takes no input: the passages are in its own zip. If one can't be found afterwards it
fails, and the deploy with it.
"""

import logging
from typing import TYPE_CHECKING

from claims_handling.adapters.knowledge_base import PassagesNotIndexedError
from claims_handling_pipeline.task import Handler, build_policy_index

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import PolicyIndex
    from claims_handling_pipeline.task import Payload

_log = logging.getLogger(__name__)


async def index_policy(policy: PolicyIndex, _event: Payload) -> dict[str, object]:
    """Index them all and say how many; name the ones that are missing."""
    try:
        return {"indexed": await policy.replace_passages()}
    except PassagesNotIndexedError as error:
        for passage_id in error.passage_ids:
            _log.error("passage not indexed", extra={"passage_id": passage_id})
        raise


handler = Handler("index_policy", index_policy, build=build_policy_index)

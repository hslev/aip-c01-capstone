"""The Policy search: a question in, the best passages with their clause ids out.

``{"question": ..., "topic": ...}``; the topic may be left out. Its role reaches the
search index and nothing else, so whoever may call it can't reach a Claim through it.
"""

import logging
from typing import TYPE_CHECKING

from claims_handling.application import PolicyQuestion, policy_topic_named
from claims_handling_pipeline.task import Handler, build_policy_index

if TYPE_CHECKING:
    from claims_handling_pipeline.compose import PolicyIndex
    from claims_handling_pipeline.task import Payload

_log = logging.getLogger(__name__)


async def search_policy(policy: PolicyIndex, event: Payload) -> dict[str, object]:
    """Search once; ``waited_ms`` tells a slow search from a paused database."""
    text, topic = event.get("question"), event.get("topic")
    question = PolicyQuestion(
        # A model fills these in, so either can be anything.
        text=text if isinstance(text, str) else "",
        topic=None if topic is None else policy_topic_named(topic),
    )
    found = await policy.search.find(question)
    _log.info(
        "policy searched",
        extra={"count": len(found.passages), "waited_ms": found.waited_ms},
    )
    return {
        "passages": [
            {
                "id": passage.id,
                "topic": passage.topic.value,
                "clause_ids": list(passage.clause_ids),
                "text": passage.text,
            }
            for passage in found.passages
        ],
        "waited_ms": found.waited_ms,
    }


handler = Handler("search_policy", search_policy, build=build_policy_index)

"""The Policy's Bedrock Knowledge Base, whose index is in our own Aurora."""

from claims_handling.adapters.knowledge_base.index import (
    IndexTarget,
    KnowledgeBasePolicyIndex,
    PassagesNotIndexedError,
    PolicyIndexFailedError,
    PolicyIndexUnavailableError,
    connect_to_ingestion,
)
from claims_handling.adapters.knowledge_base.search import (
    KnowledgeBasePolicySearch,
    connect_to_retrieval,
)
from claims_handling.adapters.knowledge_base.waking import Patience

__all__ = [
    "IndexTarget",
    "KnowledgeBasePolicyIndex",
    "KnowledgeBasePolicySearch",
    "PassagesNotIndexedError",
    "Patience",
    "PolicyIndexFailedError",
    "PolicyIndexUnavailableError",
    "connect_to_ingestion",
    "connect_to_retrieval",
]

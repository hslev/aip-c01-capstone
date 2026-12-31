"""The ports in memory, for tests of use cases and of entrypoints.

They live here, not among the tests, because every deployable's tests need them. One
contract suite holds each to the same behaviour as the real adapter.
"""

from claims_handling.adapters.in_memory.claims import InMemoryClaims
from claims_handling.adapters.in_memory.documents import InMemoryDocumentLinks
from claims_handling.adapters.in_memory.live_updates import (
    InMemoryClaimEvents,
    InMemoryConnections,
    InMemorySockets,
)
from claims_handling.adapters.in_memory.metrics import InMemoryMetrics
from claims_handling.adapters.in_memory.pipeline_runs import (
    InMemoryPipelineRuns,
    InMemoryReviewSignals,
)
from claims_handling.adapters.in_memory.policy_search import InMemoryPolicySearch
from claims_handling.adapters.in_memory.settlement_sheets import (
    InMemorySettlementSheets,
)

__all__ = [
    "InMemoryClaimEvents",
    "InMemoryClaims",
    "InMemoryConnections",
    "InMemoryDocumentLinks",
    "InMemoryMetrics",
    "InMemoryPipelineRuns",
    "InMemoryPolicySearch",
    "InMemoryReviewSignals",
    "InMemorySettlementSheets",
    "InMemorySockets",
]

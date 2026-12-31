"""Claims Handling adapters: implementations of application ports."""

from claims_handling.adapters.in_memory import (
    InMemoryClaimEvents,
    InMemoryClaims,
    InMemoryConnections,
    InMemoryDocumentLinks,
    InMemoryMetrics,
    InMemoryPipelineRuns,
    InMemoryPolicySearch,
    InMemoryReviewSignals,
    InMemorySettlementSheets,
    InMemorySockets,
)
from claims_handling.adapters.metrics import METRIC_NAMESPACE, IngestCounters, Metric
from claims_handling.adapters.system import SystemClock, Uuid7Ids

# What this context may log besides, for ``configure_logging(fields=...)``.
LOG_FIELDS = frozenset({"claim_id", "passage_id", "sub", "upload_id", "waited_ms"})

__all__ = [
    "LOG_FIELDS",
    "METRIC_NAMESPACE",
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
    "IngestCounters",
    "Metric",
    "SystemClock",
    "Uuid7Ids",
]

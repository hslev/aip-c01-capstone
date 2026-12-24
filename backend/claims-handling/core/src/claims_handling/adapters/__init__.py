"""Claims Handling adapters: implementations of application ports."""

from claims_handling.adapters.in_memory import (
    InMemoryClaims,
    InMemoryDocumentLinks,
    InMemoryMetrics,
    InMemoryPipelineRuns,
    InMemoryReviewSignals,
)
from claims_handling.adapters.metrics import METRIC_NAMESPACE, IngestCounters, Metric
from claims_handling.adapters.system import SystemClock, Uuid7Ids

# The ids this context may log, for ``configure_logging(fields=...)``.
LOG_FIELDS = frozenset({"claim_id", "sub", "upload_id"})

__all__ = [
    "LOG_FIELDS",
    "METRIC_NAMESPACE",
    "InMemoryClaims",
    "InMemoryDocumentLinks",
    "InMemoryMetrics",
    "InMemoryPipelineRuns",
    "InMemoryReviewSignals",
    "IngestCounters",
    "Metric",
    "SystemClock",
    "Uuid7Ids",
]

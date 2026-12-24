"""Claims Handling adapters: implementations of application ports."""

from claims_handling.adapters.in_memory import (
    InMemoryClaims,
    InMemoryDocumentLinks,
    InMemoryMetrics,
    InMemoryReviewSignals,
)
from claims_handling.adapters.system import SystemClock, UnconnectedMetrics, Uuid7Ids

# The ids this context may log, for ``configure_logging(fields=...)``.
LOG_FIELDS = frozenset({"claim_id", "sub", "upload_id"})

__all__ = [
    "LOG_FIELDS",
    "InMemoryClaims",
    "InMemoryDocumentLinks",
    "InMemoryMetrics",
    "InMemoryReviewSignals",
    "SystemClock",
    "UnconnectedMetrics",
    "Uuid7Ids",
]

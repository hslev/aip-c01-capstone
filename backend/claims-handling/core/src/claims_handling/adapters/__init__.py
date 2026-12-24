"""Claims Handling adapters: implementations of application ports."""

from claims_handling.adapters.in_memory import InMemoryClaims
from claims_handling.adapters.metrics import METRIC_NAMESPACE, Metric
from claims_handling.adapters.system import SystemClock, Uuid7Ids

# The ids this context may log, for ``configure_logging(fields=...)``.
LOG_FIELDS = frozenset({"claim_id", "sub", "upload_id"})

__all__ = [
    "LOG_FIELDS",
    "METRIC_NAMESPACE",
    "InMemoryClaims",
    "Metric",
    "SystemClock",
    "Uuid7Ids",
]

"""What the WebSocket's Lambdas call themselves in logs, spans and metrics.

Importing it sets the logging and the tracing up, so every handler's module does.
"""

from capstone_platform import configure_logging
from capstone_platform.metrics import Metrics
from capstone_platform.tracing import configure_tracing, trace_id
from claims_handling.adapters import LOG_FIELDS, METRIC_NAMESPACE

SERVICE = "claims-handling-live"
# The names are in ``claims_handling.adapters.Metric``.
metrics = Metrics(namespace=METRIC_NAMESPACE, service=SERVICE)

configure_logging(
    service=SERVICE,
    first_party=["claims_handling", "claims_handling_live", "capstone_platform"],
    fields=LOG_FIELDS,
    trace_id=trace_id,
)
configure_tracing(distribution=SERVICE)

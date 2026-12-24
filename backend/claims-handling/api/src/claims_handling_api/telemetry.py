"""What the API calls itself in logs, spans and metrics, and what it counts with."""

from capstone_platform.metrics import Metrics
from claims_handling.adapters import METRIC_NAMESPACE

SERVICE = "claims-handling-api"
# The names are in ``claims_handling.adapters.Metric``.
metrics = Metrics(namespace=METRIC_NAMESPACE, service=SERVICE)

"""What the pipeline calls itself in logs, spans and metrics, and how it counts."""

from capstone_platform.metrics import Metrics
from claims_handling.adapters import METRIC_NAMESPACE

SERVICE = "claims-handling-pipeline"
# The names are in ``claims_handling.adapters.Metric``.
metrics = Metrics(namespace=METRIC_NAMESPACE, service=SERVICE)

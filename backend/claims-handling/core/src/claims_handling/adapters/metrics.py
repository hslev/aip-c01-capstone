"""The context's custom metrics. The stack's alarms and dashboard use these names."""

from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import timedelta

    from capstone_platform.metrics import Metrics

# CloudWatch groups them under it. One dimension, `service`: see `capstone_platform`.
METRIC_NAMESPACE = "ClaimsHandling"


class Metric(StrEnum):
    """Each name is a metric on the bill. Ten are free, in the whole account."""

    # The guard found nothing to do: an event delivered twice, or an old upload.
    STALE_RUNS = "StaleRuns"
    # What Bedrock Data Automation bills, and how long it took per document.
    PAGES_EXTRACTED = "PagesExtracted"
    EXTRACTION_SECONDS = "ExtractionSeconds"
    # An API answer of 500: a bug, never the caller's or a dependency's doing.
    UNEXPECTED_ERRORS = "UnexpectedErrors"
    # A Claim reached Awaiting Review without fields, for whatever reason.
    EXTRACTIONS_FAILED = "ExtractionsFailed"
    # From Awaiting Review to a submitted Review.
    REVIEW_WAIT_SECONDS = "ReviewWaitSeconds"
    # A run still waits: it couldn't be told of a Review, or of a new document.
    REVIEW_SIGNALS_FAILED = "ReviewSignalsFailed"
    # An open page didn't hear that its Claim changed; it asks again by itself.
    NOTIFIER_SENDS_FAILED = "NotifierSendsFailed"
    # A run stopped waiting for a Review, because its document was replaced.
    SUPERSEDED_RUNS = "SupersededRuns"
    # A Claim reached Awaiting Review with its fields but without a Redacted Copy.
    REDACTIONS_FAILED = "RedactionsFailed"


class IngestCounters:
    """Implements ``IngestMetrics`` and ``SocketMetrics`` for one deployable."""

    def __init__(self, metrics: Metrics) -> None:
        """Write to ``metrics``."""
        self._metrics = metrics

    def extraction_failed(self) -> None:
        """Count it."""
        self._metrics.count(Metric.EXTRACTIONS_FAILED)

    def review_waited(self, wait: timedelta) -> None:
        """Record it in seconds."""
        self._metrics.seconds(Metric.REVIEW_WAIT_SECONDS, wait.total_seconds())

    def review_signal_failed(self) -> None:
        """Count it."""
        self._metrics.count(Metric.REVIEW_SIGNALS_FAILED)

    def send_failed(self) -> None:
        """Count it."""
        self._metrics.count(Metric.NOTIFIER_SENDS_FAILED)

    def run_superseded(self) -> None:
        """Count it."""
        self._metrics.count(Metric.SUPERSEDED_RUNS)

    def redaction_failed(self) -> None:
        """Count it."""
        self._metrics.count(Metric.REDACTIONS_FAILED)

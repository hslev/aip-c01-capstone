"""The context's custom metrics. The stack's alarms and dashboard use these names."""

from enum import StrEnum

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

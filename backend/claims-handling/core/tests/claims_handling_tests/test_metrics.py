"""The custom metrics: their budget, and what the use cases count."""

import json
from datetime import timedelta
from typing import TYPE_CHECKING

from capstone_platform.metrics import Metrics
from claims_handling.adapters import METRIC_NAMESPACE, IngestCounters, Metric

if TYPE_CHECKING:
    import pytest

FREE = 10


def test_the_metrics_stay_in_the_free_tier() -> None:
    """The eleventh costs $0.30 a month; native AWS metrics and logs come first."""
    assert len(Metric) <= FREE


def test_what_the_use_cases_count_reaches_cloudwatch_by_name(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The alarm and the dashboard ask for these names."""
    counters = IngestCounters(Metrics(namespace=METRIC_NAMESPACE, service="api"))

    counters.extraction_failed()
    counters.review_waited(timedelta(hours=2))
    counters.review_signal_failed()
    counters.send_failed()
    counters.run_superseded()
    counters.redaction_failed()

    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [
        lines[0]["ExtractionsFailed"],
        lines[1]["ReviewWaitSeconds"],
        lines[2]["ReviewSignalsFailed"],
        lines[3]["NotifierSendsFailed"],
        lines[4]["SupersededRuns"],
        lines[5]["RedactionsFailed"],
    ] == [[1.0], [7200.0], [1.0], [1.0], [1.0], [1.0]]

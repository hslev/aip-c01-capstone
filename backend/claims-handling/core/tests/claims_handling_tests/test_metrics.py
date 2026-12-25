"""The custom metrics: their budget, and what the use cases count."""

import json
from abc import ABC, abstractmethod
from collections import Counter
from datetime import timedelta
from typing import Protocol, override

import pytest

from capstone_platform.metrics import Metrics
from claims_handling.adapters import (
    METRIC_NAMESPACE,
    IngestCounters,
    InMemoryMetrics,
    Metric,
)
from claims_handling.application import IngestMetrics, SocketMetrics

FREE = 10


class _Both(IngestMetrics, SocketMetrics, Protocol):
    """One object implements the two ports."""


def test_the_metrics_stay_in_the_free_tier() -> None:
    """The eleventh costs $0.30 a month; native AWS metrics and logs come first."""
    assert len(Metric) <= FREE


class MetricsContract(ABC):
    """What counting promises. It never raises, so there are no errors to cover."""

    @pytest.fixture
    @abstractmethod
    def metrics(self) -> _Both:
        """Nothing counted yet."""

    @abstractmethod
    def counted(
        self, metrics: _Both, capsys: pytest.CaptureFixture[str]
    ) -> dict[str, float]:
        """Every number, by the name that the alarms and the dashboard ask for."""

    def test_each_count_is_a_number_of_its_own(
        self, metrics: _Both, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Two that were swapped would raise the wrong alarm."""
        metrics.extraction_failed()
        for _ in range(2):
            metrics.review_signal_failed()
        for _ in range(3):
            metrics.send_failed()
        for _ in range(4):
            metrics.run_superseded()
        for _ in range(5):
            metrics.redaction_failed()
        metrics.review_waited(timedelta(hours=2))

        assert self.counted(metrics, capsys) == {
            "ExtractionsFailed": 1,
            "ReviewSignalsFailed": 2,
            "NotifierSendsFailed": 3,
            "SupersededRuns": 4,
            "RedactionsFailed": 5,
            "ReviewWaitSeconds": 7200,
        }


class TestInMemoryMetrics(MetricsContract):
    """The fake of the use-case tests."""

    @override
    @pytest.fixture
    def metrics(self) -> _Both:
        """One object for both ports."""
        return InMemoryMetrics()

    @override
    def counted(
        self, metrics: _Both, capsys: pytest.CaptureFixture[str]
    ) -> dict[str, float]:
        """It shows them as attributes."""
        assert isinstance(metrics, InMemoryMetrics)
        (wait,) = metrics.review_waits
        return {
            "ExtractionsFailed": metrics.failed_extractions,
            "ReviewSignalsFailed": metrics.failed_signals,
            "NotifierSendsFailed": metrics.failed_sends,
            "SupersededRuns": metrics.superseded_runs,
            "RedactionsFailed": metrics.failed_redactions,
            "ReviewWaitSeconds": wait.total_seconds(),
        }


class TestIngestCounters(MetricsContract):
    """The adapter, which prints what CloudWatch reads."""

    @override
    @pytest.fixture
    def metrics(self) -> _Both:
        """One object for both ports."""
        return IngestCounters(Metrics(namespace=METRIC_NAMESPACE, service="api"))

    @override
    def counted(
        self, metrics: _Both, capsys: pytest.CaptureFixture[str]
    ) -> dict[str, float]:
        """Add up the lines."""
        found = Counter[str]()
        for line in capsys.readouterr().out.splitlines():
            document = json.loads(line)
            for name in set(Metric) & document.keys():
                found[name] += sum(document[name])
        return dict(found)

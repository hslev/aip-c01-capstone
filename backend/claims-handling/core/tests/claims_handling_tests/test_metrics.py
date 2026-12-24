"""The budget for custom metrics."""

from claims_handling.adapters import Metric

FREE = 10


def test_the_metrics_stay_in_the_free_tier() -> None:
    """The eleventh costs $0.30 a month; native AWS metrics and logs come first."""
    assert len(Metric) <= FREE

"""What CloudWatch reads out of the log: one embedded metric per call (#112)."""

import json
from typing import TYPE_CHECKING

from capstone_platform.metrics import Metrics

if TYPE_CHECKING:
    import pytest


def test_a_metric_is_one_line_under_its_service(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Alarms name a namespace, one dimension and a unit; another one never fires."""
    metrics = Metrics(namespace="Ours", service="svc")

    metrics.count("PagesRead", 3)
    metrics.seconds("ReadSeconds", 41.5)

    pages, duration = [json.loads(line) for line in capsys.readouterr().out.split()]
    assert pages["_aws"]["CloudWatchMetrics"] == [
        {
            "Namespace": "Ours",
            "Dimensions": [["service"]],
            "Metrics": [{"Name": "PagesRead", "Unit": "Count"}],
        }
    ]
    assert (pages["service"], pages["PagesRead"]) == ("svc", [3.0])
    assert duration["ReadSeconds"] == [41.5]
    (directive,) = duration["_aws"]["CloudWatchMetrics"]
    assert directive["Metrics"] == [{"Name": "ReadSeconds", "Unit": "Seconds"}]


def test_a_metric_that_cant_be_written_stops_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The work is done by the time it is counted; it must not run again for that."""

    def broken(*_args: object, **_kwargs: object) -> None:
        raise OSError

    monkeypatch.setattr("builtins.print", broken)

    Metrics(namespace="Ours", service="svc").count("PagesRead")

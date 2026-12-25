"""Custom metrics, for what AWS's own don't say.

Needs the ``telemetry`` extra. CloudWatch reads them from the function's log
(embedded metric format), so writing one is a log line and no call. Powertools
prints it past the logging setup, whose allowlist would drop it.
"""

import contextlib

from aws_lambda_powertools.metrics import MetricUnit, single_metric


class Metrics:
    """The metrics of one deployable.

    ``service`` is their only dimension, and there is no way to add another: every
    new combination of values is a metric of its own on the bill.
    """

    def __init__(self, *, namespace: str, service: str) -> None:
        """Write under ``namespace``, the same one for a whole context."""
        self._namespace = namespace
        self._service = service

    def count(self, name: str, value: int = 1) -> None:
        """Record that ``name`` happened ``value`` times."""
        self._write(name, MetricUnit.Count, value)

    def seconds(self, name: str, value: float) -> None:
        """Record how long ``name`` took."""
        self._write(name, MetricUnit.Seconds, value)

    def _write(self, name: str, unit: MetricUnit, value: float) -> None:
        # What is counted has already happened, and must not be repeated or undone
        # because it couldn't be written down.
        with (
            contextlib.suppress(OSError),
            single_metric(
                name=name,
                unit=unit,
                value=value,
                namespace=self._namespace,
                default_dimensions={"service": self._service},
            ),
        ):
            pass

"""Counters to read back."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import timedelta


class InMemoryMetrics:
    """Implements ``IngestMetrics`` and ``SocketMetrics``; shows what was counted."""

    def __init__(self) -> None:
        """Start at nothing."""
        self.failed_extractions = 0
        self.failed_redactions = 0
        self.failed_signals = 0
        self.failed_sends = 0
        self.superseded_runs = 0
        self.review_waits: list[timedelta] = []

    def extraction_failed(self) -> None:
        """Count it."""
        self.failed_extractions += 1

    def review_waited(self, wait: timedelta) -> None:
        """Keep it."""
        self.review_waits.append(wait)

    def review_signal_failed(self) -> None:
        """Count it."""
        self.failed_signals += 1

    def send_failed(self) -> None:
        """Count it."""
        self.failed_sends += 1

    def run_superseded(self) -> None:
        """Count it."""
        self.superseded_runs += 1

    def redaction_failed(self) -> None:
        """Count it."""
        self.failed_redactions += 1

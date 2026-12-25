"""What is counted."""

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from datetime import timedelta


class IngestMetrics(Protocol):
    """What the operators count. Never raises, and never names a Claim."""

    def extraction_failed(self) -> None:
        """A Claim reached Awaiting Review without fields."""
        ...

    def review_waited(self, wait: timedelta) -> None:
        """A Review was submitted, that long after the Claim began to wait for it."""
        ...

    def review_signal_failed(self) -> None:
        """A run waits on: it couldn't be told of a Review or a new document."""
        ...

    def run_superseded(self) -> None:
        """A run that waited for a Review ended, as its document was replaced."""
        ...

    def redaction_failed(self) -> None:
        """A Claim reached Awaiting Review with its fields but no Redacted Copy."""
        ...


class SocketMetrics(Protocol):
    """What the operators count of the sockets. Never raises, never names a Claim."""

    def send_failed(self) -> None:
        """An open page didn't get its message."""
        ...

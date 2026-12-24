"""The real clock and id generator, and metrics that go nowhere yet."""

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import timedelta


class SystemClock:
    """Implements ``Clock``."""

    def now(self) -> datetime:
        """Now, in UTC."""
        return datetime.now(UTC)


class Uuid7Ids:
    """Implements ``IdGenerator``."""

    def new_id(self) -> uuid.UUID:
        """A UUIDv7."""
        return uuid.uuid7()


class UnconnectedMetrics:
    """Implements ``IngestMetrics`` by counting nothing.

    Stands where the CloudWatch adapter goes once observability (#112) is merged:
    ``ExtractionsFailed``, ``ReviewWaitSeconds`` and ``ReviewSignalsFailed``.
    """

    def extraction_failed(self) -> None:
        """Nothing yet."""

    def review_waited(self, wait: timedelta) -> None:
        """Nothing yet."""

    def review_signal_failed(self) -> None:
        """Nothing yet."""

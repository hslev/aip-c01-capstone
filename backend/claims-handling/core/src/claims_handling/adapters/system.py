"""The real clock and id generator."""

import uuid
from datetime import UTC, datetime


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

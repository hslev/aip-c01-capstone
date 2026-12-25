"""The clock and new ids."""

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from datetime import datetime
    from uuid import UUID


class Clock(Protocol):
    """The current moment."""

    def now(self) -> datetime:
        """Now, in UTC."""
        ...


class IdGenerator(Protocol):
    """New identifiers."""

    def new_id(self) -> UUID:
        """A UUIDv7: ids sort by the time they were made."""
        ...

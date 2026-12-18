"""Claims Handling domain: pure value objects and rules, no I/O.

Skeleton placeholder (#43): #12 replaces it with real domain code.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Money:
    """A non-negative amount in US cents."""

    cents: int

    def __post_init__(self) -> None:
        """Reject negative amounts."""
        if self.cents < 0:
            msg = f"Money cannot be negative, got {self.cents} cents"
            raise ValueError(msg)


__all__ = ["Money"]

"""Claims Handling domain: pure value objects and rules, no I/O.

Skeleton placeholder (#43): #12 replaces it with real domain code.
"""

from dataclasses import dataclass
from typing import override


class ClaimsHandlingError(Exception):
    """Category root of every Claims Handling error (ADR 0003); never raised bare."""


class InvalidInput(ClaimsHandlingError, ValueError):
    """Category: the caller sent something the context can't accept (API 422)."""


@dataclass(kw_only=True)
class NegativeAmountError(InvalidInput):
    """A Money amount below zero. The amount stays out of the message."""

    @override
    def __str__(self) -> str:
        """Say what was wrong without echoing the value."""
        return "Money cannot be negative"


@dataclass(frozen=True, slots=True, kw_only=True, order=True)
class Money:
    """A non-negative amount in US cents; amounts compare by value."""

    cents: int

    def __post_init__(self) -> None:
        """Reject negative amounts."""
        if self.cents < 0:
            raise NegativeAmountError


__all__ = ["ClaimsHandlingError", "InvalidInput", "Money", "NegativeAmountError"]

"""Portfolio Analytics domain: pure value objects and rules, no I/O.

Skeleton placeholder (#43): later epics replace it with real domain code.
"""

from dataclasses import dataclass

_STATE_CODE_LENGTH = 2


@dataclass(frozen=True, slots=True)
class Region:
    """One US state, identified by its two-letter upper-case postal code."""

    code: str

    def __post_init__(self) -> None:
        """Reject anything that is not a two-letter upper-case code."""
        if len(self.code) != _STATE_CODE_LENGTH or not (
            self.code.isalpha() and self.code.isupper()
        ):
            msg = f"Region must be a two-letter state code, got {self.code!r}"
            raise ValueError(msg)


__all__ = ["Region"]

"""Claim Number: the identifier people read, write down and say aloud."""

import re
from dataclasses import dataclass
from typing import override

from claims_handling.domain.errors import InvalidInput

_FORMAT = re.compile(r"CLM-([0-9]{4})-([0-9]{6})")
_LARGEST = 999_999


@dataclass(kw_only=True)
class MalformedClaimNumberError(InvalidInput):
    """Not ``CLM-YYYY-NNNNNN``."""

    @override
    def __str__(self) -> str:
        return "a Claim Number reads CLM-YYYY-NNNNNN"


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimNumber:
    """The ``sequence``-th Claim opened in a UTC ``year``."""

    year: int
    sequence: int

    def __post_init__(self) -> None:
        """Reject a sequence that wouldn't fit six digits."""
        if not 1 <= self.sequence <= _LARGEST:
            raise MalformedClaimNumberError

    @classmethod
    def parse(cls, text: str) -> ClaimNumber:
        """Read ``CLM-YYYY-NNNNNN``."""
        match = _FORMAT.fullmatch(text)
        if match is None:
            raise MalformedClaimNumberError
        return cls(year=int(match[1]), sequence=int(match[2]))

    @override
    def __str__(self) -> str:
        return f"CLM-{self.year:04d}-{self.sequence:06d}"

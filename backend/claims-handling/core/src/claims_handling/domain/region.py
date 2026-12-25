"""Region: the state, district or territory a Claim is grouped by."""

from dataclasses import dataclass
from typing import override

from claims_handling.domain.errors import FieldProblem, InvalidInput

_STATES = (
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT "
    "NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY"
)
# The District of Columbia, and the five inhabited territories.
_OTHERS = "DC AS GU MP PR VI"
REGION_CODES = frozenset(f"{_STATES} {_OTHERS}".split())


@dataclass(kw_only=True)
class UnknownRegionError(InvalidInput):
    """No Region has that code. The value stays out of the message."""

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        """Point at the Region."""
        return (FieldProblem(field="region", code="unknown_region"),)

    @override
    def __str__(self) -> str:
        return "no such Region"


@dataclass(frozen=True, slots=True, kw_only=True)
class Region:
    """A Region by its two-letter postal code."""

    code: str

    def __post_init__(self) -> None:
        """Reject a code that names no Region."""
        if self.code not in REGION_CODES:
            raise UnknownRegionError

    @classmethod
    def parse(cls, text: str) -> Region:
        """Read a Region as a person types it: case and outer spaces don't count."""
        return cls(code=text.strip().upper())

    @override
    def __str__(self) -> str:
        return self.code

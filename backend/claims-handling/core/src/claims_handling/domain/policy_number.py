"""Policy number: which flood policy a Claim is made under."""

import re
from dataclasses import dataclass
from typing import override

from claims_handling.domain.errors import FieldProblem, InvalidInput

_FORMAT = re.compile(r"[A-Z]{2}[0-9]{8}")
_SEPARATORS = re.compile(r"[\s-]+")
# In running text, where "on 09-26-2024" also is two letters and eight digits.
_DAY = r"(?:0?[1-9]|1[0-2])[\s-]+(?:0?[1-9]|[12][0-9]|3[01])"
_DATE = rf"(?:{_DAY}[\s-]+(?:19|20)[0-9]{{2}}|(?:19|20)[0-9]{{2}}[\s-]+{_DAY})(?![0-9])"
_IN_TEXT = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z][\s-]*[A-Za-z]"
    rf"(?![\s-]*{_DATE})(?:[\s-]*[0-9]){{8}}(?![0-9])"
)


@dataclass(kw_only=True)
class MalformedPolicyNumberError(InvalidInput):
    """Not two letters and eight digits. The value is PII, so it isn't repeated."""

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        """Point at the policy number."""
        return (FieldProblem(field="policy_number", code="malformed_policy_number"),)

    @override
    def __str__(self) -> str:
        return "a policy number is two letters and eight digits"


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyNumber:
    """A policy number in its one canonical form, so equal ones compare equal."""

    value: str

    def __post_init__(self) -> None:
        """Reject anything but the canonical form."""
        if not _FORMAT.fullmatch(self.value):
            raise MalformedPolicyNumberError

    @classmethod
    def parse(cls, text: str) -> PolicyNumber:
        """Read one as people write it: case, spaces and hyphens don't count."""
        return cls(value=_SEPARATORS.sub("", text).upper())

    @override
    def __str__(self) -> str:
        return self.value


def find_policy_numbers(text: str) -> tuple[tuple[int, int], ...]:
    """Where policy numbers stand in ``text``, however they are written: start, end.

    Rather one too many than one too few, as what is found gets masked. Only what
    reads as a date is left out.
    """
    return tuple(match.span() for match in _IN_TEXT.finditer(text))

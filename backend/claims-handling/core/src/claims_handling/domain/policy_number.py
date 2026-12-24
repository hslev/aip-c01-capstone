"""Policy number: which flood policy a Claim is made under."""

import re
from dataclasses import dataclass
from typing import override

from claims_handling.domain.errors import FieldProblem, InvalidInput

_FORMAT = re.compile(r"[A-Z]{2}[0-9]{8}")
_SEPARATORS = re.compile(r"[\s-]+")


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

"""The text of the Policy."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

from claims_handling.domain import NotFound

if TYPE_CHECKING:
    from claims_handling.domain import Clause


@dataclass(kw_only=True)
class UnknownClauseError(NotFound):
    """The Policy has no clause with that id.

    The id may be a model's or a caller's own words, so the message leaves it out.
    """

    clause_id: str

    @override
    def __str__(self) -> str:
        return "the Policy has no such clause"


class PolicyText(Protocol):
    """The Policy, clause by clause. Always at hand: no call leaves the process."""

    @property
    def edition(self) -> str:
        """The edition the clause ids belong to; another one numbers differently."""
        ...

    def clause(self, clause_id: str) -> Clause:
        """The clause with exactly this id, written like ``III.A.8.a.3``.

        Raises:
            UnknownClauseError: the Policy has no such clause.
        """
        ...

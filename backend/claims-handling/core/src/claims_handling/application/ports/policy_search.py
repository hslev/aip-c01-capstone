"""Finding the passages of the Policy that answer a question."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol, override

from claims_handling.domain import Forbidden, Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from claims_handling.domain import Passage, PolicyQuestion


class PolicySearchUnavailableError(Unavailable):
    """The search can't answer now, or its database didn't wake in time."""


class PolicySearchFailedError(UpstreamFailed):
    """The search refused the call or gave an answer we can't read."""


@dataclass(kw_only=True)
class PolicySearchDeniedError(Forbidden):
    """The caller may not search the Policy; neither time nor other words help."""

    # IAM stops whoever may not reach the search at all, Cedar whoever may reach it but
    # not use this tool.
    denied_by: Literal["cedar", "iam"]

    @override
    def __str__(self) -> str:
        return f"{self.denied_by} denied the Policy search"


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyFindings:
    """What a search found. No passages is an answer too, not a failure."""

    # At most five, best first.
    passages: tuple[Passage, ...]
    # How long the search waited for its paused database to wake; 0 if it was awake.
    waited_ms: int


class PolicySearch(Protocol):
    """Finds passages by meaning and by words, whatever the caller calls things."""

    async def find(self, question: PolicyQuestion) -> PolicyFindings:
        """The best passages, never one that searches leave out.

        A paused database is waited for, up to a minute.

        Raises:
            PolicySearchDeniedError: this caller may not search.
            PolicySearchUnavailableError: no answer now, or the database never woke.
            PolicySearchFailedError: asking again won't help.
        """
        ...

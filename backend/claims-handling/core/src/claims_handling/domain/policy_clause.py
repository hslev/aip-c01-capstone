"""Clause: one numbered provision of the Policy, named by its printed path."""

from dataclasses import dataclass
from typing import NewType

# The printed labels from article to clause, such as "III.A.8.a.3". Stable only within
# one edition of the Policy.
ClauseId = NewType("ClauseId", str)


@dataclass(frozen=True, slots=True, kw_only=True)
class LaterParagraph:
    """A paragraph of a clause that is printed further on, among its subclauses.

    The Policy doesn't number these, and some decide the outcome, such as the flood
    exception to the sewer-backup exclusion.
    """

    # The clause it is printed after.
    after: ClauseId
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Clause:
    """One clause without its subclauses, in the Policy's own words."""

    id: ClauseId
    # As printed, from the article down; a clause with a heading has its own last.
    headings: tuple[str, ...]
    # What stands before the subclauses, a paragraph a line; empty after a bare heading.
    opening: str
    later: tuple[LaterParagraph, ...] = ()

    @property
    def text(self) -> str:
        """Everything the clause itself says, a paragraph a line."""
        paragraphs = (self.opening, *(later.text for later in self.later))
        return "\n".join(filter(None, paragraphs))

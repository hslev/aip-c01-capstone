"""A Policy search by shared words, for tests of whatever asks one."""

import re
from typing import TYPE_CHECKING

from claims_handling.adapters.policy import policy_clauses
from claims_handling.application import PolicyFindings
from claims_handling.domain import passages_of

if TYPE_CHECKING:
    from claims_handling.application import PolicyQuestion

_BEST = 5
# Shorter ones, like "the", are in every passage.
_WORD = re.compile(r"\w{4,}")


def _words(text: str) -> frozenset[str]:
    return frozenset(_WORD.findall(text.lower()))


class InMemoryPolicySearch:
    """Implements ``PolicySearch`` over the real passages."""

    def __init__(self) -> None:
        """Answer every question, until a test sets ``failure`` or ``waited_ms``."""
        self.failure: Exception | None = None
        self.waited_ms = 0

    async def find(self, question: PolicyQuestion) -> PolicyFindings:
        """Rank by how many of the question's words a passage has."""
        if self.failure is not None:
            raise self.failure
        asked = _words(question.text)
        shared = [
            (len(asked & _words(passage.text)), passage)
            for passage in passages_of(policy_clauses())
            if passage.searchable and question.topic in {None, passage.topic}
        ]
        ranked = sorted(shared, key=lambda pair: pair[0], reverse=True)
        return PolicyFindings(
            passages=tuple(passage for score, passage in ranked if score)[:_BEST],
            waited_ms=self.waited_ms,
        )

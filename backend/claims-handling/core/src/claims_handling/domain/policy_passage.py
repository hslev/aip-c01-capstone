"""Passage: a clause of the Policy with everything under it, as a search finds it.

Many clauses mean nothing without their lead-in, so the Policy is cut here and not by
the search service. Every line names its clause, so that exact clauses can be cited.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, override

from claims_handling.domain.errors import InvalidInput

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from claims_handling.domain.policy_clause import Clause, ClauseId

_MAX_CHARACTERS = 2_000


class PolicyTopic(StrEnum):
    """What a passage is about; a search can be narrowed to one."""

    DEFINITIONS = "definitions"
    BUILDING_COVERAGE = "building_coverage"
    CONTENTS_COVERAGE = "contents_coverage"
    OTHER_COVERAGES = "other_coverages"
    NOT_INSURED = "not_insured"
    EXCLUSIONS = "exclusions"
    DEDUCTIBLES = "deductibles"
    LOSS_SETTLEMENT = "loss_settlement"
    GENERAL_TERMS = "general_terms"

    @property
    def searchable(self) -> bool:
        """Whether a search may return its passages; the rest is filtered out."""
        return self not in _NOT_SEARCHABLE


_NOT_SEARCHABLE = frozenset({PolicyTopic.OTHER_COVERAGES, PolicyTopic.GENERAL_TERMS})

# The longest matching clause id decides. General terms are left out of every search, so
# what decides coverage or an amount is filed elsewhere, wherever it is printed.
_TOPICS = {
    "I": PolicyTopic.BUILDING_COVERAGE,
    "II": PolicyTopic.DEFINITIONS,
    "III": PolicyTopic.BUILDING_COVERAGE,
    "III.B": PolicyTopic.CONTENTS_COVERAGE,
    "III.C": PolicyTopic.OTHER_COVERAGES,
    "III.D": PolicyTopic.OTHER_COVERAGES,
    "IV": PolicyTopic.NOT_INSURED,
    "V": PolicyTopic.EXCLUSIONS,
    "VI": PolicyTopic.DEDUCTIBLES,
    "VII": PolicyTopic.GENERAL_TERMS,
    "VII.A": PolicyTopic.LOSS_SETTLEMENT,  # pairs and sets
    "VII.B": PolicyTopic.LOSS_SETTLEMENT,  # other insurance
    "VII.D": PolicyTopic.LOSS_SETTLEMENT,  # coverage reduced for unpaid premium
    "VII.F": PolicyTopic.EXCLUSIONS,  # a hazard the policyholder increased
    "VII.H.3": PolicyTopic.LOSS_SETTLEMENT,  # repair or takeover instead of payment
    "VII.L": PolicyTopic.LOSS_SETTLEMENT,  # salvage
    "VII.M": PolicyTopic.LOSS_SETTLEMENT,  # appraisal
    "VII.Q": PolicyTopic.LOSS_SETTLEMENT,  # continuous lake flooding
    "VII.R": PolicyTopic.LOSS_SETTLEMENT,
    "VIII": PolicyTopic.GENERAL_TERMS,
    "VIII.A": PolicyTopic.EXCLUSIONS,  # void for fraud
    "VIII.B": PolicyTopic.EXCLUSIONS,  # void for other reasons
    "VIII.D.3": PolicyTopic.EXCLUSIONS,  # payment under one policy only
    "IX": PolicyTopic.GENERAL_TERMS,
    "X": PolicyTopic.GENERAL_TERMS,
}


@dataclass(kw_only=True)
class UnfiledClauseError(InvalidInput):
    """No topic covers this clause, so nobody decided whether a search may find it."""

    clause_id: ClauseId

    @override
    def __str__(self) -> str:
        return f"clause {self.clause_id} has no topic"


@dataclass(frozen=True, slots=True, kw_only=True)
class Passage:
    """One result of a Policy search."""

    # The clause it holds, or the first and last of several: "IV.1-IV.9". It can't be
    # cited; ``clause_ids`` can.
    id: str
    topic: PolicyTopic
    # Every clause with a line in it, headings and lead-ins included, in print order.
    clause_ids: tuple[ClauseId, ...]
    # A line per heading and paragraph, each as "[III.A.8.b] Clean-up."
    text: str

    @property
    def searchable(self) -> bool:
        """Whether a search may return it; the rest is indexed but filtered out."""
        return self.topic.searchable


def _parent(clause_id: str) -> str:
    return clause_id.rpartition(".")[0]


def _self_and_ancestors(clause_id: str) -> Iterator[str]:
    while clause_id:
        yield clause_id
        clause_id = _parent(clause_id)


def _topic(clause_id: ClauseId) -> PolicyTopic:
    for prefix in _self_and_ancestors(clause_id):
        if prefix in _TOPICS:
            return _TOPICS[prefix]
    raise UnfiledClauseError(clause_id=clause_id)


class _Cutter:
    """Cuts one Policy; holds it as printed lines and as a tree."""

    def __init__(self, clauses: Sequence[Clause]) -> None:
        self._topics = {clause.id: _topic(clause.id) for clause in clauses}
        self._lines: list[tuple[ClauseId, str]] = []
        self._children: dict[str, list[ClauseId]] = {}
        self._headed: set[ClauseId] = set()
        # Each clause with everything under it.
        self._within: dict[str, set[ClauseId]] = {}
        headings: dict[str, int] = {}
        later = [
            (paragraph.after, clause.id, paragraph.text)
            for clause in clauses
            for paragraph in clause.later
        ]
        for clause in clauses:
            self._children.setdefault(_parent(clause.id), []).append(clause.id)
            for outer in _self_and_ancestors(clause.id):
                self._within.setdefault(outer, set()).add(clause.id)
            headings[clause.id] = len(clause.headings)
            if len(clause.headings) > headings.get(_parent(clause.id), 0):
                self._headed.add(clause.id)
                # Without its printed label, which the clause id repeats.
                self._add(clause.id, clause.headings[-1].partition(". ")[2])
            self._add(clause.id, clause.opening)
            for after, owner, text in later:
                if after == clause.id:
                    self._add(owner, text)

    def cut(self) -> tuple[Passage, ...]:
        """Every passage, in print order."""
        return tuple(
            self._passage(group)
            for article in self._children.get("", ())
            for group in self._groups(article)
        )

    def _add(self, clause_id: ClauseId, text: str) -> None:
        self._lines.extend((clause_id, line) for line in text.split("\n") if line)

    def _groups(self, clause_id: ClauseId) -> list[list[ClauseId]]:
        """The clause alone, or if it's too long its subclauses, grouped to fit."""
        children = self._children.get(clause_id, [])
        if not children or self._fits([clause_id]):
            return [[clause_id]]
        groups: list[list[ClauseId]] = []
        for child in children:
            parts = self._groups(child)
            if parts == [[child]] and groups and self._joins(child, groups[-1]):
                groups[-1].append(child)
            else:
                groups.extend(parts)
        return groups

    def _joins(self, clause_id: ClauseId, group: list[ClauseId]) -> bool:
        """Whether it's a neighbour of the group's clauses and there is room.

        A clause with a heading is a subject of its own and stays by itself.
        """
        return (
            clause_id not in self._headed
            and _parent(group[-1]) == _parent(clause_id)
            and self._fits([*group, clause_id])
        )

    def _fits(self, group: list[ClauseId]) -> bool:
        topics = {self._topics[held] for held in self._held(group)}
        return len(topics) == 1 and len(self._text(group)) <= _MAX_CHARACTERS

    def _held(self, group: list[ClauseId]) -> set[ClauseId]:
        """The clauses of the group and everything under them."""
        return {held for outer in group for held in self._within[outer]}

    def _printed(self, group: list[ClauseId]) -> list[tuple[ClauseId, str]]:
        """The group's lines, with those of the clauses around it."""
        shown = self._held(group) | set(_self_and_ancestors(group[0]))
        return [line for line in self._lines if line[0] in shown]

    def _text(self, group: list[ClauseId]) -> str:
        return "\n".join(f"[{owner}] {line}" for owner, line in self._printed(group))

    def _passage(self, group: list[ClauseId]) -> Passage:
        return Passage(
            id=group[0] if len(group) == 1 else f"{group[0]}-{group[-1]}",
            topic=self._topics[group[0]],
            clause_ids=tuple(dict.fromkeys(owner for owner, _ in self._printed(group))),
            text=self._text(group),
        )


def passages_of(clauses: Sequence[Clause]) -> tuple[Passage, ...]:
    """Cut the Policy, given whole and in print order, into its passages.

    A passage is a clause with everything under it. One over about 2,000 characters, or
    over more than one topic, is split between its subclauses, and each part repeats the
    headings and the words of the clauses around it.

    Raises:
        UnfiledClauseError: a clause has no topic yet.
    """
    return _Cutter(clauses).cut()

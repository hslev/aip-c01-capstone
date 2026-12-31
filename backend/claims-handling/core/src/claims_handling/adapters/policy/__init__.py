"""The Policy, packed with the code as two generated files: clauses and passages."""

import json
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from typing import TYPE_CHECKING, Any

from claims_handling.application.ports import UnknownClauseError
from claims_handling.domain import Clause, ClauseId, LaterParagraph

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


@dataclass(frozen=True, slots=True, kw_only=True)
class PassageFile:
    """One passage as the Knowledge Base takes it in."""

    id: str
    text: str
    # What a search can filter on, and what comes back with the passage.
    metadata: Mapping[str, str | bool | Sequence[str]]


def _packed(name: str) -> Any:  # noqa: ANN401 -- a file we generate (expires 2027-12-31)
    packed = files("claims_handling.adapters.policy").joinpath(name)
    return json.loads(packed.read_text(encoding="utf-8"))


@cache
def _document() -> dict[str, Any]:
    return _packed("clauses.json")


@cache
def policy_clauses() -> tuple[Clause, ...]:
    """Every clause of the Policy, in the order it is printed in."""
    return tuple(
        Clause(
            id=ClauseId(clause["id"]),
            headings=tuple(clause["headings"]),
            opening=clause["text"],
            later=tuple(
                LaterParagraph(after=ClauseId(later["after"]), text=later["text"])
                for later in clause.get("later", ())
            ),
        )
        for clause in _document()["clauses"]
    )


@cache
def _by_id() -> Mapping[str, Clause]:
    return {clause.id: clause for clause in policy_clauses()}


def passage_files() -> tuple[PassageFile, ...]:
    """Every passage of the Policy, in print order.

    From a file and not from ``passages_of``, because a deploy indexes them again when
    that file changes.
    """
    return tuple(PassageFile(**entry) for entry in _packed("passages.json"))


class PackedPolicyText:
    """``PolicyText`` from the packed file, read once per process."""

    @property
    def edition(self) -> str:
        """The edition the packed file was generated from."""
        return str(_document()["edition"])

    def clause(self, clause_id: str) -> Clause:
        """Look the clause up by its exact id."""
        try:
            return _by_id()[clause_id]
        except KeyError:
            raise UnknownClauseError(clause_id=clause_id) from None


__all__ = ["PackedPolicyText", "PassageFile", "passage_files", "policy_clauses"]

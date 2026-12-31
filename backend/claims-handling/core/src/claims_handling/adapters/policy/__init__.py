"""The Policy, packed with the code as a generated file of clauses."""

import json
from functools import cache
from importlib.resources import files
from typing import TYPE_CHECKING, Any

from claims_handling.application.ports import UnknownClauseError
from claims_handling.domain import Clause, ClauseId, LaterParagraph

if TYPE_CHECKING:
    from collections.abc import Mapping


@cache
def _document() -> dict[str, Any]:
    packed = files("claims_handling.adapters.policy").joinpath("clauses.json")
    return json.loads(packed.read_text(encoding="utf-8"))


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


__all__ = ["PackedPolicyText", "policy_clauses"]

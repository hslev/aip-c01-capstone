"""Write the Policy's clauses, read from the eCFR's XML, and its passages, for packing.

Run by this package's ``gen`` task, so ``//:gen-check`` fails when the packed file no
longer matches its source or how we cut it.
"""

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claims_handling.adapters.policy.ecfr import read_clauses
from claims_handling.domain import passages_of

if TYPE_CHECKING:
    from claims_handling.domain import Clause, Passage

_PACKAGE = Path(__file__).resolve().parents[1]
# 44 CFR part 61, Appendix A(1), as the eCFR published it on that day: unmodified.
_SOURCE = _PACKAGE / "policy/sfip-dwelling-form-ecfr-2026-12-23.xml"
_TARGETS = _PACKAGE / "src/claims_handling/adapters/policy"
# FEMA's name for this text; the XML doesn't have it.
_EDITION = "F-122 / October 2021"


def _entry(clause: Clause) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": clause.id,
        "headings": clause.headings,
        "text": clause.opening,
    }
    if clause.later:
        entry["later"] = [
            {"after": later.after, "text": later.text} for later in clause.later
        ]
    return entry


def _file(passage: Passage) -> dict[str, Any]:
    return {
        "id": passage.id,
        "text": passage.text,
        "metadata": {
            "passage_id": passage.id,
            "topic": passage.topic,
            "searchable": passage.searchable,
            "clause_ids": passage.clause_ids,
        },
    }


def _write(name: str, content: object) -> None:
    (_TARGETS / name).write_text(
        json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    clauses = read_clauses(_SOURCE.read_bytes())
    document = {
        "edition": _EDITION,
        "source": _SOURCE.name,
        "clauses": [_entry(clause) for clause in clauses],
    }
    _write("clauses.json", document)
    _write("passages.json", [_file(passage) for passage in passages_of(clauses)])

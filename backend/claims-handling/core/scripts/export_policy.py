"""Write the Policy's clauses, read from the eCFR's XML, to the file the code packs.

Run by this package's ``gen`` task, so ``//:gen-check`` fails when the packed file no
longer matches its source.
"""

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claims_handling.adapters.policy.ecfr import read_clauses

if TYPE_CHECKING:
    from claims_handling.domain import Clause

_PACKAGE = Path(__file__).resolve().parents[1]
# 44 CFR part 61, Appendix A(1), as the eCFR published it on that day: unmodified.
_SOURCE = _PACKAGE / "policy/sfip-dwelling-form-ecfr-2026-12-23.xml"
_TARGET = _PACKAGE / "src/claims_handling/adapters/policy/clauses.json"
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


if __name__ == "__main__":
    document = {
        "edition": _EDITION,
        "source": _SOURCE.name,
        "clauses": [_entry(clause) for clause in read_clauses(_SOURCE.read_bytes())],
    }
    _TARGET.write_text(
        json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

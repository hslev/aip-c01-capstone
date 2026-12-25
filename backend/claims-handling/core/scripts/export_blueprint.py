"""Write the extraction blueprint to the stack that deploys it.

Run by this package's ``gen`` task, so ``//:gen-check`` fails when the field
definition changed and the blueprint didn't. claimgen's ground truth is checked
against the same file.
"""

import json
from pathlib import Path

from claims_handling.adapters.bda import blueprint

_TARGET = (
    Path(__file__).resolve().parents[4]
    / "infra/stacks/claims-handling/blueprints/proof-of-loss.json"
)

if __name__ == "__main__":
    _TARGET.parent.mkdir(exist_ok=True)
    _TARGET.write_text(json.dumps(blueprint(), indent=2) + "\n")

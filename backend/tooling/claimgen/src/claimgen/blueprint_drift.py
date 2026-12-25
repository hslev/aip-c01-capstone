"""Field gate: claimgen and the deployed blueprint name the same fields.

claimgen has its own list of the form's fields, so that an eval doesn't mark Claims
Handling's work with its own answers. The price is two lists: a field that is only in
one of them would be extracted and never scored, or scored and never extracted. Rule:

- ``claimgen-fields``: a field path is in ``FIELD_PATHS`` or in the blueprint, not both.

Run as ``python -m claimgen.blueprint_drift <blueprint.json>``. Each violation is one
line ``<path>: <rule id>: <detail>``.
"""

import json
import sys
from pathlib import Path

from claimgen.source_record import FIELD_PATHS


def drifted_fields(blueprint: str) -> list[str]:
    """What is wrong with the fields of a Bedrock Data Automation blueprint."""
    schema = json.loads(blueprint)
    paths: set[str] = set()
    for name, leaf in schema["properties"].items():
        if "$ref" in leaf:
            group = schema["definitions"][leaf["$ref"].rpartition("/")[2]]
            paths |= {f"{name}.{sub}" for sub in group["properties"]}
        else:
            paths.add(name)
    return [
        *(f"{path} is unknown to claimgen" for path in sorted(paths - FIELD_PATHS)),
        *(f"claimgen's {path} is missing" for path in sorted(FIELD_PATHS - paths)),
    ]


def main() -> int:
    """Compare claimgen with the blueprint file named on the command line."""
    file = Path(sys.argv[1])
    drifted = drifted_fields(file.read_text())
    for detail in drifted:
        sys.stderr.write(f"{file}: claimgen-fields: {detail}\n")
    return 1 if drifted else 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["drifted_fields", "main"]

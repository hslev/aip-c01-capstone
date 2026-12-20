"""Export every event model in ``contracts.EVENT_SCHEMAS`` to ``schemas/``.

Run by this package's ``gen`` task. Output is deterministic (sorted keys,
2-space indent, trailing newline), so ``//:gen-check`` sees drift only when a
model changed. The script owns ``schemas/``: a file no model produces is deleted.
"""

import json
from pathlib import Path

from contracts import EVENT_SCHEMAS

_SCHEMAS_DIR = Path(__file__).resolve().parents[1] / "schemas"
_DIALECT = "https://json-schema.org/draft/2020-12/schema"


def main() -> None:
    """Write one ``<stem>.json`` per event model and drop stale files."""
    _SCHEMAS_DIR.mkdir(exist_ok=True)
    wanted = set()
    for stem, model in EVENT_SCHEMAS.items():
        schema = {"$schema": _DIALECT, **model.model_json_schema(mode="validation")}
        path = _SCHEMAS_DIR / f"{stem}.json"
        path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
        wanted.add(path)
    for stale in set(_SCHEMAS_DIR.glob("*.json")) - wanted:
        stale.unlink()


if __name__ == "__main__":
    main()

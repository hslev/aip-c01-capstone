"""Wrap an event JSON Schema as an OpenAPI 3.1 document for ``oasdiff breaking``.

Usage: ``python -I wrap_as_openapi.py <schema.json> <openapi.json>``

oasdiff ignores component schemas no operation references, so the root model
becomes the body of one request, and ``$defs`` move to ``components.schemas``
with their ``$ref``s rewritten. As a request body, the schema is judged from
the consumer's side: a removed or narrowed field is breaking (#41).
"""

import json
import sys
from pathlib import Path

_DEFS_REF = "#/$defs/"
_COMPONENTS_REF = "#/components/schemas/"


def _rewrite_refs(node: object) -> object:
    if isinstance(node, dict):
        return {
            key: (
                value.replace(_DEFS_REF, _COMPONENTS_REF, 1)
                if key == "$ref" and isinstance(value, str)
                else _rewrite_refs(value)
            )
            for key, value in node.items()
        }
    if isinstance(node, list):
        return [_rewrite_refs(item) for item in node]
    return node


def wrap(schema: dict[str, object]) -> dict[str, object]:
    """Return an OpenAPI document whose only request body is ``schema``."""
    body = {k: v for k, v in schema.items() if k not in {"$defs", "$schema"}}
    defs = schema.get("$defs", {})
    title = str(schema.get("title", "Event"))
    return {
        "openapi": "3.1.0",
        "info": {"title": title, "version": "0"},
        "paths": {
            "/event": {
                "post": {
                    "operationId": "publish",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {"schema": _rewrite_refs(body)}
                        },
                    },
                    "responses": {"204": {"description": "Accepted"}},
                }
            }
        },
        "components": {"schemas": _rewrite_refs(defs)},
    }


def main(argv: list[str]) -> None:
    """Read the schema at ``argv[1]`` and write the wrapped document to ``argv[2]``."""
    source, target = Path(argv[1]), Path(argv[2])
    target.write_text(json.dumps(wrap(json.loads(source.read_text())), indent=2))


if __name__ == "__main__":
    main(sys.argv)

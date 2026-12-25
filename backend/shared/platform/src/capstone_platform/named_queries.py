"""Named queries: SQL kept in ``.sql`` files, looked up by name.

A file holds blocks, each headed by ``-- name: <query_name>``. SQL in its own
files can be linted, and a gate can prepare every query against the real schema.
"""

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from importlib.resources.abc import Traversable

_HEADER = re.compile(r"^-- name: (\w+)[ \t]*$", re.MULTILINE)


def load_queries(folder: Traversable) -> Mapping[str, str]:
    """Read every ``.sql`` file in ``folder`` once, at cold start.

    Raises:
        ValueError: two queries share a name, or a file has SQL before its first
            header; either would make a query unreachable.
    """
    queries: dict[str, str] = {}
    for entry in sorted(folder.iterdir(), key=lambda e: e.name):
        if not entry.name.endswith(".sql"):
            continue
        preamble, *blocks = _HEADER.split(entry.read_text())
        if re.sub(r"--.*", "", preamble).strip():
            msg = f"{entry.name}: SQL before the first `-- name:` header"
            raise ValueError(msg)
        for name, sql in zip(blocks[::2], blocks[1::2], strict=True):
            if name in queries:
                msg = f"{entry.name}: query {name} is defined twice"
                raise ValueError(msg)
            queries[name] = sql.strip().removesuffix(";")
    return queries

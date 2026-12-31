"""The one logging setup: JSON lines holding only what an allowlist names.

A denylist or a redacting pattern has to know every shape personal data can
take. This formatter needs to know only what is safe, so anything new stays out
until someone lists it.
"""

import json
import logging
import sys
import traceback
from datetime import UTC, datetime
from pathlib import PurePath
from typing import TYPE_CHECKING, TextIO, override
from uuid import UUID

if TYPE_CHECKING:
    from collections.abc import Callable, Collection

# What any deployable may log. A context adds its own ids through `fields`.
TECHNICAL_FIELDS = frozenset(
    {
        "aws_denied_resource",
        "aws_error_code",
        "aws_request_id",
        "count",
        "dependency",
        "duration_ms",
        "error_category",
        "error_leaf",
        "execution_arn",
        "migration",
        "operation",
        "request_id",
        "route",
        "sqlstate",
        "status",
    }
)
_WITHHELD = "(library message withheld)"


def configure_logging(
    *,
    service: str,
    first_party: Collection[str],
    fields: Collection[str] = (),
    stream: TextIO | None = None,
    trace_id: Callable[[], str | None] = lambda: None,
) -> None:
    """Route every logger of the process through the allowlist formatter.

    Call it once, at module scope of the entrypoint. It replaces the root
    logger's handlers (Lambda installs one that prints messages as they are), so
    libraries and warnings go through it too.

    ``first_party`` names our own packages: only their message *templates* are
    logged, never the arguments. Any other logger's text is withheld, because a
    library may already have put a value into it. ``fields`` are the ``extra``
    keys to keep besides the technical ones; every other key is dropped.
    ``trace_id`` gives the trace a line belongs to (``capstone_platform.tracing``).
    """
    handler = logging.StreamHandler(stream or sys.stdout)
    handler.setFormatter(
        _AllowlistFormatter(
            service=service,
            first_party=frozenset(first_party),
            fields=TECHNICAL_FIELDS | frozenset(fields),
            trace_id=trace_id,
        )
    )
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    logging.captureWarnings(capture=True)


class _AllowlistFormatter(logging.Formatter):
    def __init__(
        self,
        *,
        service: str,
        first_party: frozenset[str],
        fields: frozenset[str],
        trace_id: Callable[[], str | None],
    ) -> None:
        super().__init__()
        self._service = service
        self._first_party = first_party
        self._fields = fields
        self._trace_id = trace_id

    @override
    def format(self, record: logging.LogRecord) -> str:
        ours = record.name.partition(".")[0] in self._first_party
        template = record.msg if ours and isinstance(record.msg, str) else _WITHHELD
        line: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "service": self._service,
            "logger": record.name,
            "location": f"{record.module}:{record.lineno}",
            "message": template,
        }
        trace_id = self._trace_id()
        if trace_id is not None:
            line["trace_id"] = trace_id
        for name in sorted(self._fields & record.__dict__.keys()):
            value = record.__dict__[name]
            if isinstance(value, UUID):
                line[name] = str(value)
            elif isinstance(value, str | int | float | bool):
                line[name] = value
        if bool(record.exc_info) and record.exc_info[1] is not None:
            error = record.exc_info[1]
            line["exception"] = _chain(error)
            line["stack"] = [
                f"{PurePath(frame.filename).name}:{frame.lineno} {frame.name}"
                for frame in traceback.extract_tb(error.__traceback__)
            ]
        return json.dumps(line)


def _chain(error: BaseException) -> list[str]:
    names: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        names.append(type(current).__name__)
        current = current.__cause__ or current.__context__
    return names

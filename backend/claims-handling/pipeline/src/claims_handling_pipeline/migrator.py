"""The migrator Lambda: ``claims_handling_pipeline.migrator.handler``.

OpenTofu invokes it during ``apply``, before it updates the code that needs the
new schema. It takes no input: the migrations are in its own zip.
"""

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from capstone_platform import HandlerRunner, configure_logging
from capstone_platform.migrations import MigrationError
from capstone_platform.tracing import configure_tracing, trace_id
from claims_handling_pipeline.compose import compose_migration
from claims_handling_pipeline.settings import Settings

if TYPE_CHECKING:
    from collections.abc import Mapping

_log = logging.getLogger(__name__)

configure_logging(
    service="claims-handling-migrator",
    first_party=["claims_handling", "claims_handling_pipeline", "capstone_platform"],
    trace_id=trace_id,
)
configure_tracing(distribution="claims-handling-pipeline")


@dataclass(kw_only=True)
class MigrationRunFailedError(Exception):
    """The run stopped. The failing leaf and file, never the database's own words."""

    leaf: str
    file: str | None = None

    @override
    def __str__(self) -> str:
        return f"migration run failed: {self.leaf} ({self.file or 'no file'})"


def handler(_event: Mapping[str, object], _context: object) -> dict[str, list[str]]:
    """Apply what the database is missing and name the files applied.

    Raises:
        MigrationRunFailedError: nothing after the last whole file was applied.
            It fails the ``apply``, so no code that needs the schema goes out.
    """
    settings = Settings()
    runner = HandlerRunner(max_workers=settings.concurrency)
    try:
        applied = runner.run(compose_migration(settings)())
    except Exception as error:  # noqa: BLE001 -- the entrypoint's one catch-all (expires 2027-12-31)
        _log.exception("migration run failed")
        file = error.file if isinstance(error, MigrationError) else None
        # `from None`: Lambda prints an uncaught error, and Postgres quotes rows.
        raise MigrationRunFailedError(leaf=type(error).__name__, file=file) from None
    finally:
        runner.close()
    _log.info("migration run finished", extra={"count": len(applied)})
    return {"applied": applied}

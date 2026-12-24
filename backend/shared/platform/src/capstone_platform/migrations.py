"""Applies Atlas-written migrations through the Data API.

Atlas writes the versioned files and signs them in ``atlas.sum``, but can't apply
them: it needs a TCP connection, and there is no VPC to give it one (ADR 0005).
This runner keeps Atlas's guarantees on our side of that gap. It is forward-only.
"""

import binascii
import hashlib
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime
    from importlib.resources.abc import Traversable

    from capstone_platform.data_api import DataApi, SqlExecutor

_log = logging.getLogger(__name__)

_SUM_FILE = "atlas.sum"
_DELIMITER = re.compile(r"^-- atlas:delimiter (?P<delimiter>.+)$", re.MULTILINE)
_COMMENT_LINE = re.compile(r"^\s*--.*$", re.MULTILINE)
# One lock for every runner of a database; any constant does.
_LOCK_KEY = 7_303_014


@dataclass(kw_only=True)
class MigrationError(Exception):
    """The migrations can't be trusted or applied. Never raised bare."""


@dataclass(kw_only=True)
class TamperedMigrationsError(MigrationError):
    """The folder doesn't match its ``atlas.sum``; nothing was applied."""

    file: str

    @override
    def __str__(self) -> str:
        return f"{self.file} does not match {_SUM_FILE}; run `atlas migrate hash`"


@dataclass(kw_only=True)
class AppliedMigrationChangedError(MigrationError):
    """A file changed after this database applied it: write a new one instead."""

    file: str

    @override
    def __str__(self) -> str:
        return f"{self.file} changed after it was applied"


@dataclass(kw_only=True)
class MigrationOutOfOrderError(MigrationError):
    """A new file sorts before one already applied; rebase it with Atlas."""

    file: str

    @override
    def __str__(self) -> str:
        return f"{self.file} is older than the newest applied migration"


@dataclass(frozen=True, slots=True, kw_only=True)
class Migration:
    """One versioned file, already checked against ``atlas.sum``."""

    name: str
    checksum: str
    statements: tuple[str, ...]


def load_migrations(folder: Traversable) -> list[Migration]:
    """Read ``folder`` in version order.

    Raises:
        TamperedMigrationsError: a file was edited, added or removed without
            Atlas signing it.
    """
    files = {
        entry.name: entry.read_bytes()
        for entry in folder.iterdir()
        if entry.name.endswith(".sql")
    }
    _verify(files, folder.joinpath(_SUM_FILE).read_text())
    return [
        Migration(
            name=name,
            checksum=hashlib.sha256(files[name]).hexdigest(),
            statements=split_statements(files[name].decode()),
        )
        for name in sorted(files)
    ]


def split_statements(sql: str) -> tuple[str, ...]:
    """Split a file the way Atlas writes it: the Data API runs one at a time.

    A statement ends at a ``;`` that ends its line, or at the delimiter that an
    ``-- atlas:delimiter`` directive sets (for function bodies).
    """
    if directive := _DELIMITER.search(sql):
        delimiter = directive["delimiter"].encode().decode("unicode_escape")
        parts = sql[directive.end() :].split(delimiter)
    else:
        parts = [str(p) for p in re.split(r";[ \t]*$", sql, flags=re.MULTILINE)]
    return tuple(part.strip() for part in parts if _COMMENT_LINE.sub("", part).strip())


async def apply_migrations(
    database: DataApi, migrations: list[Migration], *, now: Callable[[], datetime]
) -> list[str]:
    """Apply what this database hasn't seen yet; return the names applied.

    Each file is one transaction, together with its row in ``schema_migrations``
    (which the first migration must create), so a failure leaves whole files
    only. A lock makes concurrent runners take turns.

    Raises:
        AppliedMigrationChangedError: an applied file has other contents now.
        MigrationOutOfOrderError: a new file sorts before an applied one.
        DataApiError: the database refused or could not answer.
    """
    applied: list[str] = []
    for migration in migrations:
        async with database.transaction() as tx:
            await tx.execute(
                "SELECT pg_advisory_xact_lock(:key)::text", {"key": _LOCK_KEY}
            )
            seen = await _applied(tx)
            if migration.name in seen:
                if seen[migration.name] != migration.checksum:
                    raise AppliedMigrationChangedError(file=migration.name)
                continue
            if any(name > migration.name for name in seen):
                raise MigrationOutOfOrderError(file=migration.name)
            for statement in migration.statements:
                await tx.execute(statement)
            await tx.execute(
                "INSERT INTO schema_migrations (version, checksum, applied_at)"
                " VALUES (:version, :checksum, :applied_at)",
                {
                    "version": migration.name,
                    "checksum": migration.checksum,
                    "applied_at": now(),
                },
            )
        applied.append(migration.name)
        _log.info("migration applied", extra={"migration": migration.name})
    return applied


async def _applied(tx: SqlExecutor) -> dict[str, str]:
    (table,) = await tx.execute(
        "SELECT to_regclass('schema_migrations') IS NOT NULL AS present"
    )
    if not table["present"]:
        return {}
    rows = await tx.execute("SELECT version, checksum FROM schema_migrations")
    return {row["version"]: row["checksum"] for row in rows}


def _verify(files: dict[str, bytes], sum_text: str) -> None:
    # Atlas's scheme: each line's hash covers every file up to and including its
    # own, and the first line covers all the other lines.
    total, *lines = sum_text.splitlines()
    signed = dict(line.rsplit(" ", 1) for line in lines)
    for name in sorted(files.keys() ^ signed.keys()):
        raise TamperedMigrationsError(file=name)
    running, overall = hashlib.sha256(), hashlib.sha256()
    for name in sorted(files):
        running.update(name.encode() + files[name])
        digest = _b64(running.digest())
        if signed[name] != f"h1:{digest}":
            raise TamperedMigrationsError(file=name)
        overall.update(name.encode() + digest.encode())
    if total != f"h1:{_b64(overall.digest())}":
        raise TamperedMigrationsError(file=_SUM_FILE)


def _b64(digest: bytes) -> str:
    return binascii.b2a_base64(digest, newline=False).decode()

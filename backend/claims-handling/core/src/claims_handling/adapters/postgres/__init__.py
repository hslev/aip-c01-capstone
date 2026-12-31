"""Claims Handling's Aurora Postgres database, reached over the Data API."""

from importlib.resources import files
from typing import TYPE_CHECKING

from claims_handling.adapters.postgres.claims import PostgresClaims
from claims_handling.adapters.postgres.connection import DatabaseAddress, connect
from claims_handling.adapters.postgres.policy_index_login import (
    connect_to_secrets,
    set_policy_index_password,
)
from claims_handling.adapters.postgres.settlement_sheets import (
    PostgresSettlementSheets,
)

if TYPE_CHECKING:
    from importlib.resources.abc import Traversable

_PACKAGE = files("claims_handling.adapters.postgres")

# Package data, so every zip that ships this package can read them.
MIGRATIONS: Traversable = _PACKAGE.joinpath("migrations")
QUERIES: Traversable = _PACKAGE.joinpath("queries")

__all__ = [
    "MIGRATIONS",
    "QUERIES",
    "DatabaseAddress",
    "PostgresClaims",
    "PostgresSettlementSheets",
    "connect",
    "connect_to_secrets",
    "set_policy_index_password",
]

"""Gate: Postgres can prepare every named query against the migrated schema."""

import re
from typing import TYPE_CHECKING

import pytest

from capstone_platform.data_api import StatementFailedError
from capstone_platform.named_queries import load_queries
from claims_handling.adapters.postgres import QUERIES

if TYPE_CHECKING:
    from capstone_platform.data_api import DataApi

pytestmark = pytest.mark.integration

# `:name`, but not the second colon of a `::type` cast.
_PARAMETER = re.compile(r"(?<![:\w]):(\w+)")


def _positional(sql: str) -> str:
    # PREPARE knows only $1, $2, ...; one name is one position throughout.
    names = list(dict.fromkeys(_PARAMETER.findall(sql)))
    return _PARAMETER.sub(lambda m: f"${names.index(m[1]) + 1}", sql)


async def test_every_named_query_fits_the_migrated_schema(
    claims_database: DataApi,
) -> None:
    """To every other gate a query is only a string, so a typo would reach dev."""
    refused: list[str] = []
    for name, sql in load_queries(QUERIES).items():
        try:
            await claims_database.execute(f"PREPARE {name} AS {_positional(sql)}")
        except StatementFailedError as error:
            refused.append(f"{name}: {error.__cause__}")

    # One line each: pytest would shorten a long list in an assert.
    if refused:
        pytest.fail("\n".join(["the schema can't run:", *refused]), pytrace=False)

"""The search index's own schema, and the user that can reach nothing else.

``migrations:drift`` compares only the ``public`` schema with ``schema.sql``, so this is
the one check of what the hand-written migration made.
"""

import json
import secrets
from dataclasses import replace
from typing import TYPE_CHECKING

import boto3
import pytest

from capstone_platform.data_api import Json, StatementFailedError

if TYPE_CHECKING:
    from capstone_platform.data_api import DataApi

pytestmark = pytest.mark.integration

VECTOR = "[" + ",".join(["0.5"] * 1024) + "]"


@pytest.fixture
async def as_bedrock(claims_database: DataApi, resource_name: str) -> DataApi:
    """The database through the login that Bedrock gets from Secrets Manager."""
    password = secrets.token_hex(16)
    await claims_database.execute(f"ALTER ROLE policy_kb_user PASSWORD '{password}'")
    secret = boto3.session.Session().client("secretsmanager")
    created = secret.create_secret(
        Name=resource_name,
        SecretString=json.dumps({"username": "policy_kb_user", "password": password}),
    )
    return replace(claims_database, secret_arn=created["ARN"])


async def test_the_table_and_its_indexes_are_what_bedrock_asks_for(
    claims_database: DataApi,
) -> None:
    """Creating the Knowledge Base fails without exactly these."""
    columns = await claims_database.execute(
        "SELECT attname::text AS name, format_type(atttypid, atttypmod)::text AS type"
        " FROM pg_attribute WHERE attrelid = 'policy_kb.passages'::regclass"
        " AND attnum > 0 ORDER BY attnum"
    )
    indexes = await claims_database.execute(
        "SELECT indexdef::text AS made FROM pg_indexes WHERE schemaname = 'policy_kb'"
        " AND tablename = 'passages' ORDER BY indexname"
    )

    assert [(column["name"], column["type"]) for column in columns] == [
        ("id", "uuid"),
        ("embedding", "vector(1024)"),
        ("chunks", "text"),
        ("metadata", "json"),
        ("custom_metadata", "jsonb"),
    ]
    made = [index["made"].partition(" USING ")[2] for index in indexes]
    assert sorted(made) == [
        "btree (id)",
        "gin (custom_metadata)",
        "gin (to_tsvector('simple'::regconfig, chunks))",
        "hnsw (embedding vector_cosine_ops) WITH (ef_construction='256')",
    ]


async def test_bedrocks_user_can_fill_and_search_the_index(
    as_bedrock: DataApi,
) -> None:
    """By meaning, by words and by metadata, the three things a search does."""
    await as_bedrock.execute(
        "INSERT INTO policy_kb.passages VALUES (gen_random_uuid(),"
        " :embedding::vector, 'Clothes washers', '{}', :metadata)",
        {"embedding": VECTOR, "metadata": Json(value={"topic": "a"})},
    )

    found = await as_bedrock.execute(
        "SELECT chunks FROM policy_kb.passages WHERE custom_metadata @> :metadata"
        " AND to_tsvector('simple', chunks) @@ to_tsquery('simple', 'washers')"
        " ORDER BY embedding <=> :embedding::vector",
        {"embedding": VECTOR, "metadata": Json(value={"topic": "a"})},
    )

    assert [row["chunks"] for row in found] == ["Clothes washers"]


async def test_bedrocks_user_can_reach_no_other_table(claims_database: DataApi) -> None:
    """Its password is with a service that has no business with a Claim."""
    reachable = await claims_database.execute(
        "SELECT oid::regclass::text AS name FROM pg_class"
        " WHERE relkind IN ('r', 'p', 'v', 'm', 'f')"
        " AND relnamespace NOT IN"
        " ('pg_catalog'::regnamespace, 'information_schema'::regnamespace)"
        " AND has_table_privilege('policy_kb_user', oid,"
        " 'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')"
    )

    assert [table["name"] for table in reachable] == ["policy_kb.passages"]


@pytest.mark.parametrize(
    "sql", ["SELECT * FROM claims", "CREATE TABLE public.planted (id int)"]
)
async def test_bedrocks_user_is_refused_elsewhere(
    as_bedrock: DataApi, sql: str
) -> None:
    """The rights hold in practice too, for reading and for making tables."""
    with pytest.raises(StatementFailedError):
        await as_bedrock.execute(sql)


async def test_a_filtered_search_looks_until_it_has_enough(
    as_bedrock: DataApi,
) -> None:
    """Otherwise the vector index stops at 40 rows and filters those."""
    (settings,) = await as_bedrock.execute(
        "SELECT session_user::text AS who,"
        " current_setting('hnsw.iterative_scan') AS scan,"
        " current_setting('hnsw.max_scan_tuples') AS most"
    )

    assert settings == {
        "who": "policy_kb_user",
        "scan": "relaxed_order",
        "most": "20000",
    }

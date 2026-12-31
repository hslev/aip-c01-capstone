"""The migrator Lambda against a real Postgres behind Floci's Data API."""

import json
from typing import TYPE_CHECKING

import boto3
import pytest

from claims_handling_pipeline.migrator import MigrationRunFailedError, handler

if TYPE_CHECKING:
    from conftest import AuroraDatabase
    from types_boto3_secretsmanager import SecretsManagerClient

pytestmark = pytest.mark.integration


@pytest.fixture
def login(floci: str, resource_name: str) -> str:  # noqa: ARG001 -- points boto3 at Floci (expires 2027-12-31)
    """The secret for the search index's user, without a value, as OpenTofu makes it."""
    created = _secrets().create_secret(Name=resource_name)
    return created["ARN"]


@pytest.fixture
def lambda_env(
    aurora_database: AuroraDatabase, login: str, monkeypatch: pytest.MonkeyPatch
) -> AuroraDatabase:
    """The environment the claims-handling stack gives the function."""
    monkeypatch.setenv(
        "CLAIMS_HANDLING_DATABASE_CLUSTER_ARN", aurora_database.cluster_arn
    )
    monkeypatch.setenv(
        "CLAIMS_HANDLING_DATABASE_SECRET_ARN", aurora_database.secret_arn
    )
    monkeypatch.setenv("CLAIMS_HANDLING_DATABASE_NAME", aurora_database.name)
    monkeypatch.setenv("CLAIMS_HANDLING_POLICY_INDEX_SECRET_ARN", login)
    for unused in (
        "INTAKE_BUCKET",
        "DATA_AUTOMATION_PROJECT_ARN",
        "DATA_AUTOMATION_PROFILE_ARN",
        "USER_POOL_ID",
    ):
        monkeypatch.setenv(f"CLAIMS_HANDLING_{unused}", "unused")
    return aurora_database


def _secrets() -> SecretsManagerClient:
    return boto3.session.Session().client("secretsmanager")


def _run_sql(
    database: AuroraDatabase, sql: str, *, secret_arn: str | None = None
) -> None:
    boto3.session.Session().client("rds-data").execute_statement(
        resourceArn=database.cluster_arn,
        secretArn=secret_arn or database.secret_arn,
        database=database.name,
        sql=sql,
    )


@pytest.mark.usefixtures("lambda_env")
def test_a_second_deploy_applies_nothing() -> None:
    """Every apply may invoke it, so running twice must be harmless."""
    first = handler({}, None)
    second = handler({}, None)

    assert first["applied"], "a new database needs every migration"
    assert second == {"applied": []}


def test_a_migration_changed_after_it_was_applied_fails_the_deploy(
    lambda_env: AuroraDatabase,
) -> None:
    """The database would otherwise keep a schema that no file describes."""
    applied = handler({}, None)["applied"]
    _run_sql(lambda_env, "UPDATE schema_migrations SET checksum = 'other'")

    with pytest.raises(MigrationRunFailedError) as caught:
        handler({}, None)

    assert caught.value.leaf == "AppliedMigrationChangedError"
    assert caught.value.file == applied[0]


def test_a_failure_never_repeats_what_postgres_said(
    lambda_env: AuroraDatabase, capsys: pytest.CaptureFixture[str]
) -> None:
    """Lambda prints an uncaught error, and Postgres quotes rows in its messages."""
    _run_sql(lambda_env, "CREATE TABLE claims (planted_name text)")

    with pytest.raises(MigrationRunFailedError) as caught:
        handler({}, None)

    assert caught.value.leaf == "StatementFailedError"
    assert caught.value.__cause__ is None
    logged = capsys.readouterr().out
    assert all(json.loads(line) for line in logged.splitlines())
    assert "already exists" not in logged + str(caught.value)


def test_the_index_user_gets_a_password_that_only_the_secret_holds(
    lambda_env: AuroraDatabase, login: str
) -> None:
    """OpenTofu makes the secret empty, so that neither its state nor git has one."""
    handler({}, None)

    _run_sql(lambda_env, "SELECT count(*) FROM policy_kb.passages", secret_arn=login)


def test_a_second_deploy_keeps_the_password(
    lambda_env: AuroraDatabase, login: str
) -> None:
    """A new one would break a search that runs meanwhile."""
    handler({}, None)
    first = _secrets().get_secret_value(SecretId=login)["SecretString"]

    handler({}, None)

    assert _secrets().get_secret_value(SecretId=login)["SecretString"] == first
    _run_sql(lambda_env, "SELECT 1", secret_arn=login)


def test_a_run_that_stopped_halfway_is_repaired_by_the_next(
    lambda_env: AuroraDatabase, login: str
) -> None:
    """The secret has a password by then, and the database another one or none."""
    handler({}, None)
    _run_sql(lambda_env, "ALTER ROLE policy_kb_user PASSWORD 'other'")

    handler({}, None)

    _run_sql(lambda_env, "SELECT 1", secret_arn=login)

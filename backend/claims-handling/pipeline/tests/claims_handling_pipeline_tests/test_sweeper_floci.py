"""The sweeper Lambda's own wiring, on a real Postgres, bucket and user pool."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import boto3
import pytest

from capstone_platform.migrations import apply_migrations, load_migrations
from capstone_platform.named_queries import load_queries
from claims_handling.adapters import SystemClock, Uuid7Ids
from claims_handling.adapters.postgres import (
    MIGRATIONS,
    QUERIES,
    PostgresClaims,
    connect,
)
from claims_handling.application import AdjusterId, OpenClaim, OpenClaimByUpload
from claims_handling_pipeline.sweeper import handler

if TYPE_CHECKING:
    from conftest import AuroraDatabase

    from claims_handling.application import Claim

# A new Aurora cluster may have to start first.
pytestmark = [pytest.mark.integration, pytest.mark.timeout(120)]


class _DaysAgo:
    """Implements ``Clock``: the Claims were opened in the past."""

    def __init__(self, days: int) -> None:
        self._days = days

    def now(self) -> datetime:
        return SystemClock().now() - timedelta(days=self._days)


@pytest.fixture
def user_pool(resource_name: str) -> str:
    """An empty pool; its id."""
    cognito = boto3.session.Session().client("cognito-idp")
    return cognito.create_user_pool(PoolName=resource_name)["UserPool"].get("Id", "")


@pytest.fixture
def bucket(resource_name: str) -> str:
    """An empty bucket that keeps versions; its name."""
    s3 = boto3.session.Session().client("s3")
    s3.create_bucket(Bucket=resource_name)
    s3.put_bucket_versioning(
        Bucket=resource_name, VersioningConfiguration={"Status": "Enabled"}
    )
    return resource_name


def _sub_of_new_user(user_pool: str, username: str) -> AdjusterId:
    created = (
        boto3.session.Session()
        .client("cognito-idp")
        .admin_create_user(UserPoolId=user_pool, Username=username)
    )
    return AdjusterId(
        next(
            attribute.get("Value", "")
            for attribute in created["User"].get("Attributes", [])
            if attribute["Name"] == "sub"
        )
    )


async def _open(claims: PostgresClaims, *, by: AdjusterId, days_ago: int) -> Claim:
    opened = OpenClaim(claims=claims, clock=_DaysAgo(days_ago), ids=Uuid7Ids())
    return await opened(
        OpenClaimByUpload(
            caller=by, caller_name="Somebody", idempotency_key=str(uuid.uuid4())
        )
    )


def test_only_the_evals_adjusters_old_claim_and_its_file_go(
    aurora_database: AuroraDatabase,
    user_pool: str,
    bucket: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Everything between the schedule and the three services, as deployed."""
    database = connect(
        cluster_arn=aurora_database.cluster_arn,
        secret_arn=aurora_database.secret_arn,
        database=aurora_database.name,
        concurrency=1,
    )
    claims = PostgresClaims(database=database, queries=load_queries(QUERIES))
    evals = _sub_of_new_user(user_pool, "evals-adjuster")
    dana = _sub_of_new_user(user_pool, "dana.reyes")

    async def three_claims() -> tuple[Claim, Claim, Claim]:
        await apply_migrations(
            database, load_migrations(MIGRATIONS), now=lambda: datetime.now(UTC)
        )
        return (
            await _open(claims, by=evals, days_ago=2),
            await _open(claims, by=evals, days_ago=0),
            await _open(claims, by=dana, days_ago=2),
        )

    old, fresh, danas = asyncio.run(three_claims())
    s3 = boto3.session.Session().client("s3")
    for claim in (old, fresh, danas):
        s3.put_object(Bucket=bucket, Key=f"claims/{claim.id}/a.pdf", Body=b"%PDF-")
    for name, value in {
        "DATABASE_CLUSTER_ARN": aurora_database.cluster_arn,
        "DATABASE_SECRET_ARN": aurora_database.secret_arn,
        "DATABASE_NAME": aurora_database.name,
        "INTAKE_BUCKET": bucket,
        "USER_POOL_ID": user_pool,
        "DATA_AUTOMATION_PROJECT_ARN": "unused",
        "DATA_AUTOMATION_PROFILE_ARN": "unused",
    }.items():
        monkeypatch.setenv(f"CLAIMS_HANDLING_{name}", value)

    assert handler({"detail-type": "Scheduled Event"}, None) == {"removed": 1}
    assert handler({"detail-type": "Scheduled Event"}, None) == {"removed": 0}

    async def left() -> set[Claim]:
        return {
            claim
            for who in (evals, dana)
            for claim in await claims.assigned_to(who, before=None, limit=9)
        }

    assert asyncio.run(left()) == {fresh, danas}
    assert {
        version.get("Key")
        for version in s3.list_object_versions(Bucket=bucket).get("Versions", [])
    } == {f"claims/{claim.id}/a.pdf" for claim in (fresh, danas)}

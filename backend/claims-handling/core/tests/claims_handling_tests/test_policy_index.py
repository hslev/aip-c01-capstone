"""Putting the Policy's passages in the Knowledge Base.

S3 is moto's; Bedrock and the database are ``KnowledgeBaseStandIn``.
"""

import json
from typing import TYPE_CHECKING

import boto3
import pytest

from claims_handling.adapters.knowledge_base import (
    IndexTarget,
    KnowledgeBasePolicyIndex,
    PassagesNotIndexedError,
    Patience,
    PolicyIndexFailedError,
    PolicyIndexUnavailableError,
    connect_to_ingestion,
)
from claims_handling.adapters.policy import PassageFile, passage_files, policy_clauses
from claims_handling.adapters.postgres import DatabaseAddress, connect
from claims_handling.adapters.s3 import connect_to_s3
from claims_handling.domain import passages_of

from .knowledge_base_stand_in import (
    ANY_ARN,
    DATA_SOURCE,
    KNOWLEDGE_BASE,
    KnowledgeBaseStandIn,
    metadata_of,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from types_boto3_s3 import S3Client

BUCKET = "agent"
FILES = tuple(
    PassageFile(
        id=name,
        text=f"[{name}] planted",
        metadata={"passage_id": name, "clause_ids": [name]},
    )
    for name in ("I", "II.A", "II.B-II.C")
)
ADDRESSES = [f"s3://{BUCKET}/passages/{file.id}.txt" for file in FILES]


@pytest.fixture
def bedrock(
    moto: str,  # noqa: ARG001 -- dummy credentials, S3, and time to build a client (expires 2027-12-31)
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[KnowledgeBaseStandIn]:
    """A Knowledge Base that will index every document."""
    stand_in = KnowledgeBaseStandIn(())
    stand_in.documents = dict.fromkeys(ADDRESSES, "INDEXED")
    monkeypatch.setenv("AWS_ENDPOINT_URL_RDS_DATA", stand_in.url)
    monkeypatch.setenv("AWS_ENDPOINT_URL_BEDROCK_AGENT", stand_in.url)
    yield stand_in
    stand_in.stop()


@pytest.fixture
def s3(bedrock: KnowledgeBaseStandIn) -> S3Client:  # noqa: ARG001 -- after moto was reset (expires 2027-12-31)
    """S3 with the empty bucket."""
    client = connect_to_s3(boto3.session.Session(region_name="us-east-1"))
    client.create_bucket(Bucket=BUCKET)
    return client


@pytest.fixture
def index(s3: S3Client) -> KnowledgeBasePolicyIndex:
    """The adapter under test."""
    session = boto3.session.Session(region_name="us-east-1")
    return KnowledgeBasePolicyIndex(
        client=connect_to_ingestion(session),
        s3=s3,
        database=connect(
            session,
            DatabaseAddress(cluster_arn=ANY_ARN, secret_arn=ANY_ARN, name="claims"),
            concurrency=1,
        ),
        target=IndexTarget(
            bucket=BUCKET, knowledge_base_id=KNOWLEDGE_BASE, data_source_id=DATA_SOURCE
        ),
        patience=Patience(timeout_s=0.5, pause_s=0.02),
    )


def _stored(s3: S3Client) -> dict[str, bytes]:
    listed = s3.list_objects_v2(Bucket=BUCKET).get("Contents", [])
    return {
        entry["Key"]: s3.get_object(Bucket=BUCKET, Key=entry["Key"])["Body"].read()
        for entry in listed
    }


def test_every_passage_of_the_policy_has_a_file() -> None:
    """A search finds only what is in one; its metadata is what a filter reads."""
    files = {file.id: file for file in passage_files()}
    passages = passages_of(policy_clauses())

    assert list(files) == [passage.id for passage in passages]
    for passage in passages:
        assert files[passage.id].text == passage.text
        assert files[passage.id].metadata.items() <= metadata_of(passage).items()
        assert files[passage.id].metadata["clause_ids"] == list(passage.clause_ids)


async def test_each_passage_is_stored_with_its_metadata_and_indexed(
    index: KnowledgeBasePolicyIndex, s3: S3Client, bedrock: KnowledgeBaseStandIn
) -> None:
    """Bedrock reads the metadata from a file of the same name beside the text."""
    assert await index.replace(FILES) == len(FILES)

    stored = _stored(s3)
    assert len(stored) == 2 * len(FILES)
    assert stored["passages/II.B-II.C.txt"] == b"[II.B-II.C] planted"
    assert json.loads(stored["passages/II.B-II.C.txt.metadata.json"]) == {
        "metadataAttributes": {"passage_id": "II.B-II.C", "clause_ids": ["II.B-II.C"]}
    }
    assert bedrock.jobs_started == 1


async def test_a_passage_that_is_gone_is_removed(
    index: KnowledgeBasePolicyIndex, s3: S3Client
) -> None:
    """Otherwise its words would still be found and cited. Other prefixes stay."""
    s3.put_object(Bucket=BUCKET, Key="passages/IX.txt", Body=b"old")
    s3.put_object(Bucket=BUCKET, Key="other/IX.txt", Body=b"kept")

    await index.replace(FILES)

    stored = _stored(s3)
    assert "passages/IX.txt" not in stored
    assert stored["other/IX.txt"] == b"kept"


@pytest.mark.parametrize(
    "status", ["FAILED", "IGNORED", "METADATA_PARTIALLY_INDEXED", None]
)
async def test_one_passage_that_is_not_indexed_fails_the_run(
    index: KnowledgeBasePolicyIndex, bedrock: KnowledgeBaseStandIn, status: str | None
) -> None:
    """The job itself still says COMPLETE; the passage is named for whoever looks."""
    if status is None:
        del bedrock.documents[ADDRESSES[1]]
    else:
        bedrock.documents[ADDRESSES[1]] = status

    with pytest.raises(PassagesNotIndexedError) as caught:
        await index.replace(FILES)

    assert caught.value.passage_ids == ("II.A",)


@pytest.mark.parametrize("state", ["FAILED", "STOPPED"])
async def test_a_job_that_failed_fails_the_run(
    index: KnowledgeBasePolicyIndex, bedrock: KnowledgeBaseStandIn, state: str
) -> None:
    """Even if the documents still look indexed, from an earlier job."""
    bedrock.job_states = ["IN_PROGRESS", state]

    with pytest.raises(PolicyIndexFailedError):
        await index.replace(FILES)


async def test_a_job_that_never_ends_is_given_up(
    index: KnowledgeBasePolicyIndex, bedrock: KnowledgeBaseStandIn
) -> None:
    """Before the function's own timeout, which wouldn't say why."""
    bedrock.job_states = ["IN_PROGRESS"]

    with pytest.raises(PolicyIndexUnavailableError):
        await index.replace(FILES)


async def test_a_document_still_being_worked_on_is_not_a_missing_one(
    index: KnowledgeBasePolicyIndex, bedrock: KnowledgeBaseStandIn
) -> None:
    """Whoever reads the failure should run it again, not look for a bad passage."""
    bedrock.documents[ADDRESSES[1]] = "IN_PROGRESS"

    with pytest.raises(PolicyIndexUnavailableError):
        await index.replace(FILES)


async def test_a_paused_database_or_another_job_is_waited_for(
    index: KnowledgeBasePolicyIndex, bedrock: KnowledgeBaseStandIn
) -> None:
    """A deploy nearly always finds the database paused."""
    bedrock.database_pauses = 1
    bedrock.start_pauses = 1
    bedrock.conflicts = 1

    assert await index.replace(FILES) == len(FILES)


async def test_a_missing_bucket_fails_the_run(
    index: KnowledgeBasePolicyIndex, s3: S3Client, bedrock: KnowledgeBaseStandIn
) -> None:
    """And nothing is indexed from files that were never written."""
    s3.delete_bucket(Bucket=BUCKET)

    with pytest.raises(PolicyIndexFailedError):
        await index.replace(FILES)

    assert bedrock.jobs_started == 0

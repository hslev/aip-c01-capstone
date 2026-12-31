"""Putting the Policy's passages in the Knowledge Base, when they change.

Bedrock reads one file per passage from S3, with its metadata in a file beside it, and
is told not to cut them any further.
"""

import asyncio
import json
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, override

from botocore.config import Config

from claims_handling.adapters.aws_errors import translated
from claims_handling.adapters.knowledge_base.waking import (
    BEDROCK,
    failures_as,
    once_awake,
)
from claims_handling.application import Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from boto3.session import Session
    from types_boto3_bedrock_agent import AgentsforBedrockClient
    from types_boto3_bedrock_agent.literals import (
        DocumentStatusType,
        IngestionJobStatusType,
    )
    from types_boto3_s3 import S3Client

    from capstone_platform.data_api import SqlExecutor
    from claims_handling.adapters.knowledge_base.waking import Patience
    from claims_handling.adapters.policy import PassageFile

# The infrastructure code points the data source at the same prefix.
_PREFIX = "passages/"
_RUNNING: frozenset[IngestionJobStatusType] = frozenset(
    {"STARTING", "IN_PROGRESS", "STOPPING"}
)
_UNDECIDED: frozenset[DocumentStatusType] = frozenset(
    {"PENDING", "STARTING", "IN_PROGRESS"}
)


class PolicyIndexUnavailableError(Unavailable):
    """A service can't answer now, or indexing took too long; run it again."""


class PolicyIndexFailedError(UpstreamFailed):
    """A service refused a call, or the indexing job failed."""


@dataclass(kw_only=True)
class PassagesNotIndexedError(PolicyIndexFailedError):
    """The job finished, but a search can't find these passages."""

    passage_ids: tuple[str, ...]

    @override
    def __str__(self) -> str:
        return f"{len(self.passage_ids)} passages are not indexed"


_bedrock_failures = partial(
    failures_as,
    unavailable=PolicyIndexUnavailableError,
    failed=PolicyIndexFailedError,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class IndexTarget:
    """Where the passages go: the bucket, and the data source that reads it."""

    bucket: str
    knowledge_base_id: str
    data_source_id: str


def connect_to_ingestion(session: Session) -> AgentsforBedrockClient:
    """Build the one client that starts and watches the indexing."""
    return session.client(
        "bedrock-agent",
        config=Config(
            connect_timeout=2,
            read_timeout=20,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )


class KnowledgeBasePolicyIndex:
    """Makes the Knowledge Base hold exactly the passages it is given."""

    def __init__(
        self,
        *,
        client: AgentsforBedrockClient,
        s3: S3Client,
        database: SqlExecutor,
        target: IndexTarget,
        patience: Patience,
    ) -> None:
        """Take the clients; ``patience`` is for the start, and again for the job."""
        self._client = client
        self._s3 = s3
        self._database = database
        self._target = target
        self._patience = patience

    async def replace(self, files: Sequence[PassageFile]) -> int:
        """Store them, have them indexed, and count them. Safe to repeat.

        Raises:
            PassagesNotIndexedError: some of them can't be found by a search.
            PolicyIndexFailedError: nothing or not everything was indexed.
            PolicyIndexUnavailableError: the same, and running it again may help.
        """
        with translated(
            "s3", unavailable=PolicyIndexUnavailableError, failed=PolicyIndexFailedError
        ):
            await asyncio.to_thread(self._store, files)
        job_id = await self._start()
        try:
            async with asyncio.timeout(self._patience.timeout_s):
                await self._finished(job_id)
                statuses = await self._until(
                    self._documents, lambda seen: _UNDECIDED.isdisjoint(seen.values())
                )
        except TimeoutError as error:
            raise PolicyIndexUnavailableError(dependency=BEDROCK) from error
        missing = tuple(
            file.id for file in files if statuses.get(self._address(file)) != "INDEXED"
        )
        if missing:
            raise PassagesNotIndexedError(dependency=BEDROCK, passage_ids=missing)
        return len(files)

    def _store(self, files: Sequence[PassageFile]) -> None:
        contents: dict[str, bytes] = {}
        for file in files:
            contents[_key(file)] = file.text.encode()
            contents[f"{_key(file)}.metadata.json"] = json.dumps(
                {"metadataAttributes": dict(file.metadata)}
            ).encode()
        for key, body in contents.items():
            self._s3.put_object(Bucket=self._target.bucket, Key=key, Body=body)
        for key in self._stored_keys():
            if key not in contents:
                self._s3.delete_object(Bucket=self._target.bucket, Key=key)

    def _stored_keys(self) -> list[str]:
        pages = self._s3.get_paginator("list_objects_v2").paginate(
            Bucket=self._target.bucket, Prefix=_PREFIX
        )
        return [entry["Key"] for page in pages for entry in page.get("Contents", [])]

    def _address(self, file: PassageFile) -> str:
        return f"s3://{self._target.bucket}/{_key(file)}"

    async def _start(self) -> str:
        with _bedrock_failures():
            started, _ = await once_awake(
                self._database,
                lambda: self._client.start_ingestion_job(
                    knowledgeBaseId=self._target.knowledge_base_id,
                    dataSourceId=self._target.data_source_id,
                ),
                patience=self._patience,
                # Another job is running, such as one that an earlier run gave up on.
                busy=frozenset({"ConflictException"}),
            )
        return started["ingestionJob"]["ingestionJobId"]

    async def _finished(self, job_id: str) -> None:
        status = await self._until(
            lambda: self._job_status(job_id), lambda status: status not in _RUNNING
        )
        if status != "COMPLETE":
            raise PolicyIndexFailedError(dependency=BEDROCK)

    async def _until[Seen](
        self, look: Callable[[], Seen], done: Callable[[Seen], bool]
    ) -> Seen:
        while True:
            with _bedrock_failures():
                seen = await asyncio.to_thread(look)
            if done(seen):
                return seen
            await asyncio.sleep(self._patience.pause_s)

    def _job_status(self, job_id: str) -> IngestionJobStatusType:
        answer = self._client.get_ingestion_job(
            knowledgeBaseId=self._target.knowledge_base_id,
            dataSourceId=self._target.data_source_id,
            ingestionJobId=job_id,
        )
        return answer["ingestionJob"]["status"]

    def _documents(self) -> dict[str, DocumentStatusType]:
        """What became of each document, by address."""
        pages = self._client.get_paginator("list_knowledge_base_documents").paginate(
            knowledgeBaseId=self._target.knowledge_base_id,
            dataSourceId=self._target.data_source_id,
        )
        return {
            document["identifier"]["s3"]["uri"]: document["status"]
            for page in pages
            for document in page["documentDetails"]
            if "s3" in document["identifier"]
        }


def _key(file: PassageFile) -> str:
    return f"{_PREFIX}{file.id}.txt"

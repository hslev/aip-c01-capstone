"""``SnapshotArchive`` behaves the same in the fake and on S3.

One contract suite over the in-memory fake the use-case tests use and over the
real adapter on moto, so the fake can't drift.
"""

from abc import ABC, abstractmethod
from datetime import date
from hashlib import md5
from typing import TYPE_CHECKING, override

import boto3
import pytest

from portfolio_analytics.adapters import S3SnapshotArchive
from portfolio_analytics.application import (
    DependencyFailedError,
    SnapshotConflictError,
    SnapshotMissingError,
)

from .builders import refresh
from .fakes import InMemorySnapshots

if TYPE_CHECKING:
    from pathlib import Path

    from types_boto3_s3 import S3Client

    from portfolio_analytics.application import PinnedRefresh, SnapshotArchive

BUCKET = "capstone-dev-portfolio-lake"


class ArchiveWorld(ABC):
    """An archive plus a way to see what it kept."""

    archive: SnapshotArchive

    @abstractmethod
    def kept_md5(self, refreshed_on: date) -> str:
        """MD5 of the file archived for that refresh."""


class FakeWorld(ArchiveWorld):
    """The in-memory fake."""

    def __init__(self) -> None:
        """Start empty."""
        self.fake = InMemorySnapshots()
        self.archive = self.fake

    @override
    def kept_md5(self, refreshed_on: date) -> str:
        return self.fake.stored[refreshed_on]


class MotoWorld(ArchiveWorld):
    """The real adapter on a freshly reset moto."""

    def __init__(self) -> None:
        """Start from an empty lake bucket."""
        self.client: S3Client = boto3.session.Session().client("s3")
        self.client.create_bucket(Bucket=BUCKET)
        self.archive = S3SnapshotArchive(client=self.client, bucket=BUCKET)

    @override
    def kept_md5(self, refreshed_on: date) -> str:
        key = f"raw/nfip_claims_v3/snapshot={refreshed_on}/NfipClaimsV3.parquet"
        body = self.client.get_object(Bucket=BUCKET, Key=key)["Body"].read()
        return md5(body, usedforsecurity=False).hexdigest()


def _file(
    folder: Path, content: bytes, refreshed_on: date = date(2026, 11, 16)
) -> PinnedRefresh:
    path = folder / "NfipClaimsV3.parquet"
    path.write_bytes(content)
    return refresh(
        file=path,
        refreshed_on=refreshed_on,
        md5=md5(content, usedforsecurity=False).hexdigest(),
    )


class SnapshotArchiveContract:
    """The contract; subclasses supply the world."""

    @pytest.fixture
    def world(self) -> ArchiveWorld:
        """The implementation under test."""
        raise NotImplementedError

    async def test_a_snapshot_is_kept_unchanged_and_can_be_stored_again(
        self, world: ArchiveWorld, tmp_path: Path
    ) -> None:
        """A load that failed later on is rerun with the same file."""
        pinned = _file(tmp_path, b"abc")

        await world.archive.store(pinned)
        await world.archive.store(pinned)

        assert world.kept_md5(pinned.refreshed_on) == pinned.md5

    async def test_another_file_never_replaces_a_snapshot(
        self, world: ArchiveWorld, tmp_path: Path
    ) -> None:
        """FEMA doesn't keep old refreshes, so ours must never be overwritten."""
        first = _file(tmp_path, b"abc")
        await world.archive.store(first)

        with pytest.raises(SnapshotConflictError):
            await world.archive.store(_file(tmp_path, b"changed"))

        assert world.kept_md5(first.refreshed_on) == first.md5

    async def test_each_refresh_has_its_own_snapshot(
        self, world: ArchiveWorld, tmp_path: Path
    ) -> None:
        """A newer refresh joins the archive beside the older one."""
        old = _file(tmp_path, b"abc")
        await world.archive.store(old)
        new = _file(tmp_path, b"newer", date(2026, 12, 14))
        await world.archive.store(new)

        assert world.kept_md5(old.refreshed_on) == old.md5
        assert world.kept_md5(new.refreshed_on) == new.md5

    async def test_a_snapshot_comes_back_byte_for_byte(
        self, world: ArchiveWorld, tmp_path: Path
    ) -> None:
        """Once FEMA moves on, the snapshot is the only place to get the file."""
        old = _file(tmp_path, b"abc")
        await world.archive.store(old)
        await world.archive.store(_file(tmp_path, b"newer", date(2026, 12, 14)))

        await world.archive.restore(old.refreshed_on, tmp_path / "restored")

        assert (tmp_path / "restored").read_bytes() == b"abc"

    async def test_a_refresh_that_was_never_archived_is_missing(
        self, world: ArchiveWorld, tmp_path: Path
    ) -> None:
        """The archive answers "no such snapshot"; that isn't an outage."""
        await world.archive.store(_file(tmp_path, b"abc"))

        with pytest.raises(SnapshotMissingError, match="2026-12-14"):
            await world.archive.restore(date(2026, 12, 14), tmp_path / "restored")

        assert not (tmp_path / "restored").exists()


class TestInMemorySnapshots(SnapshotArchiveContract):
    """The fake honours the contract."""

    @pytest.fixture
    @override
    def world(self) -> ArchiveWorld:
        return FakeWorld()


@pytest.mark.usefixtures("moto")
class TestS3SnapshotArchive(SnapshotArchiveContract):
    """The adapter honours the contract on moto."""

    @pytest.fixture
    @override
    def world(self) -> ArchiveWorld:
        return MotoWorld()


@pytest.mark.usefixtures("moto")
async def test_a_missing_bucket_is_a_failed_dependency(tmp_path: Path) -> None:
    """Loading before the stack is applied must say so, not leak botocore."""
    archive = S3SnapshotArchive(
        client=boto3.session.Session().client("s3"), bucket="not-applied-yet"
    )

    with pytest.raises(DependencyFailedError, match=r"s3 PutObject.*NoSuchBucket"):
        await archive.store(_file(tmp_path, b"abc"))


@pytest.mark.usefixtures("moto")
async def test_there_are_no_snapshots_before_the_stack_is_applied(
    tmp_path: Path,
) -> None:
    """Without the bucket, the answer to "is it archived?" is still a plain no."""
    archive = S3SnapshotArchive(
        client=boto3.session.Session().client("s3"), bucket="not-applied-yet"
    )

    with pytest.raises(SnapshotMissingError):
        await archive.restore(date(2026, 11, 16), tmp_path / "restored")

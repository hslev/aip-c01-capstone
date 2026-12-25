"""The raw snapshot archive in the lake bucket."""

import asyncio
import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

from portfolio_analytics.adapters.aws_errors import error_code, translated
from portfolio_analytics.application import SnapshotConflictError, SnapshotMissingError

if TYPE_CHECKING:
    from datetime import date
    from pathlib import Path

    from types_boto3_s3 import S3Client

    from portfolio_analytics.application import PinnedRefresh

_CHUNK_BYTES = 1024 * 1024


def snapshot_prefix(refreshed_on: date) -> str:
    """Key prefix that holds one refresh, and only that refresh's file."""
    return f"raw/nfip_claims_v3/snapshot={refreshed_on.isoformat()}/"


def _key(refreshed_on: date) -> str:
    # FEMA's own name, whatever the local copy is called: `restore` must find it.
    return f"{snapshot_prefix(refreshed_on)}NfipClaimsV3.parquet"


@dataclass(frozen=True, slots=True, kw_only=True)
class S3SnapshotArchive:
    """Implements ``SnapshotArchive`` with one write-once object per refresh.

    The conditional write makes S3 refuse a second file, and the bucket policy
    denies any other write or delete under ``raw/``. The file goes up in one PUT
    (108 MB, limit 5 GB) to an SSE-S3 bucket, so its ETag is its MD5.
    """

    client: S3Client
    bucket: str

    async def store(self, refresh: PinnedRefresh) -> None:
        """Upload the file unless this refresh is already archived."""
        key = _key(refresh.refreshed_on)
        if await asyncio.to_thread(self._put_or_read_etag, refresh, key) != refresh.md5:
            raise SnapshotConflictError(refreshed_on=refresh.refreshed_on)

    async def restore(self, refreshed_on: date, target: Path) -> None:
        """Download this refresh's object to ``target``."""
        await asyncio.to_thread(self._download, refreshed_on, target)

    def _download(self, refreshed_on: date, target: Path) -> None:
        try:
            body = self.client.get_object(Bucket=self.bucket, Key=_key(refreshed_on))[
                "Body"
            ]
            with body, target.open("wb") as file:
                shutil.copyfileobj(body, file, _CHUNK_BYTES)
        except (ClientError, BotoCoreError) as exc:
            # No bucket: the stack was never applied, so nothing was archived.
            if isinstance(exc, ClientError) and error_code(exc) in {
                "NoSuchKey",
                "NoSuchBucket",
            }:
                raise SnapshotMissingError(refreshed_on=refreshed_on) from exc
            raise translated(exc, dependency="s3", operation="GetObject") from exc

    def _put_or_read_etag(self, refresh: PinnedRefresh, key: str) -> str:
        operation = "PutObject"
        try:
            with refresh.file.open("rb") as body:
                try:
                    etag = self.client.put_object(
                        Bucket=self.bucket, Key=key, Body=body, IfNoneMatch="*"
                    )["ETag"]
                except ClientError as exc:
                    if error_code(exc) != "PreconditionFailed":
                        raise
                    operation = "HeadObject"
                    etag = self.client.head_object(Bucket=self.bucket, Key=key)["ETag"]
        except (ClientError, BotoCoreError) as exc:
            raise translated(exc, dependency="s3", operation=operation) from exc
        return etag.strip('"')


__all__ = ["S3SnapshotArchive", "snapshot_prefix"]

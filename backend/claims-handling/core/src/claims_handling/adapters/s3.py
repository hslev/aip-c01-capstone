"""The intake bucket: who may upload to it, and what was uploaded."""

import asyncio
from contextlib import contextmanager
from datetime import timedelta
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from claims_handling.adapters.aws_errors import is_transient
from claims_handling.application import (
    DocumentLink,
    DocumentNotFoundError,
    DocumentsFailedError,
    DocumentsUnavailableError,
    UploadGrant,
)

if TYPE_CHECKING:
    from collections.abc import Generator
    from datetime import datetime

    from types_boto3_s3 import S3Client
    from types_boto3_s3.type_defs import ObjectIdentifierTypeDef

    from claims_handling.domain import ClaimId, Upload

_DEPENDENCY = "s3"
_PDF = "application/pdf"
_LARGEST_BYTES = 10 * 1024 * 1024
_GOOD_FOR = timedelta(minutes=15)
_READABLE_FOR = timedelta(minutes=5)
# A HEAD has no body to name the error in, so its code is only the status.
_GONE = frozenset({"NoSuchKey", "NoSuchVersion", "404"})
# The first part of every key; the second is always the Claim's id.
_KINDS = ("claims", "extraction", "redacted")


def connect_to_s3(*, region: str) -> S3Client:
    """Build the one S3 client of a cold start.

    With regional addresses: the web page's security policy lists exactly one for
    the bucket, and botocore would otherwise sign grants for the global one.
    """
    return boto3.session.Session().client(
        "s3",
        region_name=region,
        config=Config(
            signature_version="s3v4",
            s3={"us_east_1_regional_endpoint": "regional"},
            connect_timeout=2,
            read_timeout=10,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )


class S3UploadGrants:
    """Implements ``UploadGrants`` with a presigned POST.

    A POST, not a presigned PUT: only its policy lets S3 refuse a large file.
    """

    def __init__(self, *, client: S3Client, bucket: str) -> None:
        """Take the client and the intake bucket."""
        self._client = client
        self._bucket = bucket

    async def grant(self, upload: Upload, *, now: datetime) -> UploadGrant:
        """Sign a policy that fixes the key, the content type and the size."""
        # Signing asks for the role's credentials, which may be a network call.
        signed = await asyncio.to_thread(
            self._client.generate_presigned_post,
            Bucket=self._bucket,
            Key=upload.key,
            Fields={"Content-Type": _PDF},
            Conditions=[
                {"Content-Type": _PDF},
                ["content-length-range", 1, _LARGEST_BYTES],
            ],
            ExpiresIn=int(_GOOD_FOR.total_seconds()),
        )
        return UploadGrant(
            upload_id=upload.id,
            url=signed["url"],
            fields=signed["fields"],
            expires_at=now + _GOOD_FOR,
        )


class S3DocumentLinks:
    """Implements ``DocumentLinks`` with a presigned GET."""

    def __init__(self, *, client: S3Client, bucket: str) -> None:
        """Take the client and the intake bucket."""
        self._client = client
        self._bucket = bucket

    async def link(
        self, upload: Upload, *, version_id: str, now: datetime
    ) -> DocumentLink:
        """Sign a link for that version of the upload's own key and nothing else."""
        # Signing asks for the role's credentials, which may be a network call.
        url = await asyncio.to_thread(
            self._client.generate_presigned_url,
            "get_object",
            Params={
                "Bucket": self._bucket,
                "Key": upload.key,
                "VersionId": version_id,
                # Whatever the uploader called it, no browser may run it as a page.
                "ResponseContentType": _PDF,
            },
            ExpiresIn=int(_READABLE_FOR.total_seconds()),
        )
        return DocumentLink(url=url, expires_at=now + _READABLE_FOR)


class S3Documents:
    """Implements ``Documents``."""

    def __init__(self, *, client: S3Client, bucket: str) -> None:
        """Take the client and the intake bucket."""
        self._client = client
        self._bucket = bucket

    async def read(self, upload: Upload, *, version_id: str) -> bytes:
        """Read it whole: no grant allows more than 10 MB."""
        with _translated(), _found(upload):
            return await asyncio.to_thread(self._read, upload.key, version_id)

    async def newest_version(self, upload: Upload) -> str:
        """Ask for the head of the key, without naming a version."""
        with _translated(), _found(upload):
            head = await asyncio.to_thread(
                self._client.head_object, Bucket=self._bucket, Key=upload.key
            )
        return head["VersionId"]

    def _read(self, key: str, version_id: str) -> bytes:
        response = self._client.get_object(
            Bucket=self._bucket, Key=key, VersionId=version_id
        )
        return response["Body"].read()


class S3RedactedCopies:
    """Implements ``RedactedCopies``."""

    def __init__(self, *, client: S3Client, bucket: str) -> None:
        """Take the client and the intake bucket."""
        self._client = client
        self._bucket = bucket

    async def store(self, upload: Upload, text: str) -> str:
        """Store it under the upload's own key, which starts no pipeline run."""
        with _translated():
            await asyncio.to_thread(
                self._client.put_object,
                Bucket=self._bucket,
                Key=upload.redacted_key,
                Body=text.encode(),
                ContentType="text/plain; charset=utf-8",
            )
        return upload.redacted_key


class S3ClaimFiles:
    """Implements ``ClaimFiles`` on a bucket that keeps versions."""

    def __init__(self, *, client: S3Client, bucket: str) -> None:
        """Take the client and the intake bucket."""
        self._client = client
        self._bucket = bucket

    async def delete(self, claim_id: ClaimId) -> None:
        """Delete by version id: a plain delete would only hide the file."""
        with _translated():
            for kind in _KINDS:
                # With the slash, or it would match every id that starts the same.
                await asyncio.to_thread(self._delete_under, f"{kind}/{claim_id}/")

    def _delete_under(self, prefix: str) -> None:
        pages = self._client.get_paginator("list_object_versions").paginate(
            Bucket=self._bucket, Prefix=prefix
        )
        for page in pages:
            found: list[ObjectIdentifierTypeDef] = [
                {"Key": entry.get("Key", ""), "VersionId": entry.get("VersionId", "")}
                for entry in [*page.get("Versions", []), *page.get("DeleteMarkers", [])]
            ]
            if not found:
                continue
            answer = self._client.delete_objects(
                Bucket=self._bucket, Delete={"Objects": found, "Quiet": True}
            )
            if answer.get("Errors"):
                raise DocumentsFailedError(dependency=_DEPENDENCY)


@contextmanager
def _found(upload: Upload) -> Generator[None]:
    try:
        yield
    except ClientError as error:
        if error.response["Error"].get("Code") in _GONE:
            raise DocumentNotFoundError(upload_id=upload.id) from error
        raise


@contextmanager
def _translated() -> Generator[None]:
    """Turn boto's errors into this port's, by what they mean to a caller."""
    try:
        yield
    except ClientError as error:
        if is_transient(error):
            raise DocumentsUnavailableError(dependency=_DEPENDENCY) from error
        raise DocumentsFailedError(dependency=_DEPENDENCY) from error
    except BotoCoreError as error:
        raise DocumentsUnavailableError(dependency=_DEPENDENCY) from error

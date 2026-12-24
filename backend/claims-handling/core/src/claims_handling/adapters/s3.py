"""Uploads in the intake bucket: S3 itself holds the browser to the grant."""

import asyncio
from datetime import timedelta
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config

from claims_handling.application import UploadGrant

if TYPE_CHECKING:
    from datetime import datetime

    from types_boto3_s3 import S3Client

    from claims_handling.domain import Upload

_PDF = "application/pdf"
_LARGEST_BYTES = 10 * 1024 * 1024
_GOOD_FOR = timedelta(minutes=15)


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

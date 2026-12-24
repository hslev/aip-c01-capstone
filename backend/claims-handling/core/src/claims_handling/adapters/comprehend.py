"""Finding personal details with Amazon Comprehend.

Neither the text nor what the service says about it ever reaches a log or an error:
both hold the details we are here to hide.
"""

import asyncio
import re
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from claims_handling.adapters.aws_errors import is_transient
from claims_handling.application import (
    PiiDetectorFailedError,
    PiiDetectorUnavailableError,
)
from claims_handling.domain import PiiSpan

if TYPE_CHECKING:
    from types_boto3_comprehend import ComprehendClient
    from types_boto3_comprehend.type_defs import PiiEntityTypeDef

_DEPENDENCY = "comprehend"
_BEYOND_BASIC_PLANE = re.compile("[\U00010000-\U0010ffff]")


def connect_to_comprehend(*, region: str) -> ComprehendClient:
    """Build the one Comprehend client of a cold start."""
    return boto3.session.Session().client(
        "comprehend",
        region_name=region,
        config=Config(
            connect_timeout=2,
            read_timeout=10,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )


class ComprehendPiiDetector:
    """Implements ``PiiDetector`` with one synchronous call, of up to 100 KB."""

    def __init__(self, *, client: ComprehendClient) -> None:
        """Take the client."""
        self._client = client

    async def detect(self, text: str) -> tuple[PiiSpan, ...]:
        """Ask once for the whole text, so no detail is cut in two."""
        # AWS doesn't document whether an emoji counts as one character or two. One
        # that does count as one, in its place, keeps every offset right either way.
        sent = _BEYOND_BASIC_PLANE.sub("\N{REPLACEMENT CHARACTER}", text)
        try:
            answer = await asyncio.to_thread(
                self._client.detect_pii_entities, Text=sent, LanguageCode="en"
            )
        except ClientError as error:
            if is_transient(error):
                raise PiiDetectorUnavailableError(dependency=_DEPENDENCY) from error
            raise PiiDetectorFailedError(dependency=_DEPENDENCY) from error
        except BotoCoreError as error:
            raise PiiDetectorUnavailableError(dependency=_DEPENDENCY) from error
        try:
            return tuple(_span(entity, len(text)) for entity in answer["Entities"])
        except (KeyError, ValueError) as error:
            raise PiiDetectorFailedError(dependency=_DEPENDENCY) from error


def _span(entity: PiiEntityTypeDef, length: int) -> PiiSpan:
    start, end = entity["BeginOffset"], entity["EndOffset"]
    if not 0 <= start < end <= length:
        raise ValueError
    return PiiSpan(kind=entity["Type"], start=start, end=end)

"""Finding personal details with Amazon Comprehend.

Neither the text nor what the service says about it ever reaches a log or an error:
both hold the details we are here to hide.
"""

import asyncio
import re
from functools import partial
from typing import TYPE_CHECKING

from botocore.config import Config

from claims_handling.adapters.aws_errors import translated
from claims_handling.application import (
    PiiDetectorFailedError,
    PiiDetectorUnavailableError,
)
from claims_handling.domain import InvalidPiiSpanError, PiiSpan

if TYPE_CHECKING:
    from boto3.session import Session
    from types_boto3_comprehend import ComprehendClient
    from types_boto3_comprehend.type_defs import PiiEntityTypeDef

_DEPENDENCY = "comprehend"
_translated = partial(
    translated,
    _DEPENDENCY,
    unavailable=PiiDetectorUnavailableError,
    failed=PiiDetectorFailedError,
)
_BEYOND_BASIC_PLANE = re.compile("[\U00010000-\U0010ffff]")


def connect_to_comprehend(session: Session) -> ComprehendClient:
    """Build the one Comprehend client of a cold start."""
    return session.client(
        "comprehend",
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
        with _translated():
            answer = await asyncio.to_thread(
                self._client.detect_pii_entities, Text=sent, LanguageCode="en"
            )
        try:
            found = tuple(_span(entity) for entity in answer["Entities"])
        except (KeyError, InvalidPiiSpanError) as error:
            raise PiiDetectorFailedError(dependency=_DEPENDENCY) from error
        if any(span.end > len(text) for span in found):
            raise PiiDetectorFailedError(dependency=_DEPENDENCY)
        return found


def _span(entity: PiiEntityTypeDef) -> PiiSpan:
    return PiiSpan(
        kind=entity["Type"], start=entity["BeginOffset"], end=entity["EndOffset"]
    )

"""Extraction with Bedrock Data Automation (BDA).

BDA reads the document from the intake bucket and writes its results there, under
``extraction/``. That prefix starts no pipeline run; ``claims/`` does.
"""

import asyncio
import json
from typing import TYPE_CHECKING, Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from claims_handling.adapters.aws_errors import is_transient
from claims_handling.adapters.bda.results import (
    find_outputs,
    read_custom_output,
    read_standard_output,
)
from claims_handling.application import (
    ClaimsHandlingError,
    ExtractionInterruptedError,
    ExtractionRefusedError,
    ExtractorFailedError,
    ExtractorUnavailableError,
    FinishedJob,
    UnreadableResultsError,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from types_boto3_bedrock_data_automation_runtime import (
        RuntimeforBedrockDataAutomationClient,
    )
    from types_boto3_s3 import S3Client

    from claims_handling.domain import FieldKey, Reading, Upload

_BDA = "bedrock-data-automation"
# What reading JSON of another shape raises.
_MALFORMED = (ArithmeticError, AttributeError, LookupError, TypeError, ValueError)


def connect_to_data_automation(*, region: str) -> RuntimeforBedrockDataAutomationClient:
    """Build the one BDA client of a cold start."""
    return boto3.session.Session().client(
        "bedrock-data-automation-runtime",
        region_name=region,
        config=Config(
            connect_timeout=2,
            read_timeout=15,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )


class BdaExtractor:
    """Implements ``Extractor`` and ``ExtractedTexts``. A job's id is its ARN."""

    def __init__(
        self,
        *,
        client: RuntimeforBedrockDataAutomationClient,
        s3: S3Client,
        bucket: str,
        project_arn: str,
        profile_arn: str,
    ) -> None:
        """Take the clients, the intake bucket, and which project reads on what."""
        self._client = client
        self._s3 = s3
        self._bucket = bucket
        self._project_arn = project_arn
        self._profile_arn = profile_arn

    async def start(self, upload: Upload, *, attempt: int) -> str:
        """Start the job; BDA's client token makes a repeat return the same one."""
        started = await self._call(
            lambda: self._client.invoke_data_automation_async(
                clientToken=f"{upload.id}-{attempt}",
                inputConfiguration={"s3Uri": f"s3://{self._bucket}/{upload.key}"},
                outputConfiguration={
                    "s3Uri": f"s3://{self._bucket}/extraction/"
                    f"{upload.claim_id}/{upload.id}"
                },
                dataAutomationConfiguration={
                    "dataAutomationProjectArn": self._project_arn,
                    "stage": "LIVE",
                },
                dataAutomationProfileArn=self._profile_arn,
            )
        )
        return started["invocationArn"]

    async def check(self, job_id: str) -> FinishedJob | None:
        """Ask for the job's status."""
        job = await self._call(
            lambda: self._client.get_data_automation_status(invocationArn=job_id)
        )
        match job["status"]:
            case "Success":
                return FinishedJob(
                    results_key=self._key_of(
                        job.get("outputConfiguration", {}).get("s3Uri")
                    ),
                    seconds=job.get("jobDurationInSeconds"),
                )
            case "ServiceError":
                raise ExtractionInterruptedError(dependency=_BDA)
            case "ClientError":
                raise ExtractionRefusedError(dependency=_BDA)
            case _:
                return None

    async def read(self, results_key: str) -> Mapping[FieldKey, Reading]:
        """Follow the job's metadata to what the blueprint found."""
        return await self._follow(results_key, "custom_output_path", read_custom_output)

    async def read_text(self, results_key: str) -> str:
        """Follow the job's metadata to the words of the document."""
        text = await self._follow(
            results_key, "standard_output_path", read_standard_output
        )
        if not text.strip():
            raise UnreadableResultsError(dependency=_BDA)
        return text

    async def _follow[T](
        self, results_key: str, name: str, read: Callable[[Mapping[str, Any]], T]
    ) -> T:
        metadata = await self._read_json(results_key)
        try:
            uri = find_outputs(metadata)[name]
            return read(await self._read_json(self._key_of(uri)))
        except ClaimsHandlingError:
            raise  # NotAProofOfLossError is a ValueError too
        except _MALFORMED as error:
            raise UnreadableResultsError(dependency=_BDA) from error

    async def _read_json(self, key: str) -> Any:  # noqa: ANN401 -- someone else's JSON (expires 2027-12-31)
        body = await self._call(
            lambda: self._s3.get_object(Bucket=self._bucket, Key=key)
        )
        try:
            return json.loads(await self._call(body["Body"].read))
        except ValueError as error:
            raise UnreadableResultsError(dependency=_BDA) from error

    def _key_of(self, uri: str | None) -> str:
        # Only our own bucket: a URI from a response never names another one.
        prefix = f"s3://{self._bucket}/"
        if uri is None or not uri.startswith(prefix):
            raise UnreadableResultsError(dependency=_BDA)
        return uri.removeprefix(prefix)

    async def _call[T](self, request: Callable[[], T]) -> T:
        try:
            return await asyncio.to_thread(request)
        except ClientError as error:
            if is_transient(error):
                raise ExtractorUnavailableError(dependency=_BDA) from error
            raise ExtractorFailedError(dependency=_BDA) from error
        except BotoCoreError as error:
            raise ExtractorUnavailableError(dependency=_BDA) from error

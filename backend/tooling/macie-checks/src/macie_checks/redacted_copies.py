"""A one-time Macie job over every redacted copy (#105, #120)."""

import time
import uuid
from dataclasses import dataclass
from itertools import batched
from typing import TYPE_CHECKING

from macie_checks.session import MANAGED_IDENTIFIERS

if TYPE_CHECKING:
    from types_boto3_macie2 import Macie2Client
    from types_boto3_s3 import S3Client

# Where claims-handling's redaction step writes: redacted/<claim>/<upload>.txt.
# Tooling can't import a context, so a test compares this with the stack's own list.
PREFIX = "redacted/"
# GetFindings takes no more ids at once.
_FINDINGS_PER_CALL = 50


class NotVerifiedError(Exception):
    """The check ended without an answer, which is not a pass."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RedactedCopyCheck:
    """Runs the job and waits for it."""

    macie: Macie2Client
    s3: S3Client
    account_id: str
    bucket: str
    policy_number_identifier: str
    poll_seconds: float
    settle_seconds: float
    timeout_seconds: float

    def run(self) -> tuple[int, list[str]]:
        """How many copies were read, and a line for each finding.

        Raises:
            NotVerifiedError: Some copies may not have been read.
        """
        before = self._copies()
        if not before:
            message = f"no redacted copies in {PREFIX}: run a full Eval Run first"
            raise NotVerifiedError(message)
        job = self._start()
        self._wait_for(job)
        # The job's last findings may take a moment to be listed.
        time.sleep(self.settle_seconds)
        findings = self._findings_of(job)
        # A known finding matters more than a copy that may have been missed.
        if not findings and (gone := before - self._copies()):
            message = (
                f"{len(gone)} redacted copies were deleted meanwhile: run it again"
            )
            raise NotVerifiedError(message)
        return len(before), findings

    def _copies(self) -> set[str]:
        pages = self.s3.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=PREFIX
        )
        return {
            entry.get("Key", "") for page in pages for entry in page.get("Contents", [])
        }

    def _start(self) -> str:
        token = str(uuid.uuid4())
        response = self.macie.create_classification_job(
            clientToken=token,
            name=f"verify-redacted-{token}",
            jobType="ONE_TIME",
            managedDataIdentifierSelector="INCLUDE",
            managedDataIdentifierIds=sorted(MANAGED_IDENTIFIERS),
            customDataIdentifierIds=[self.policy_number_identifier],
            s3JobDefinition={
                "bucketDefinitions": [
                    {"accountId": self.account_id, "buckets": [self.bucket]}
                ],
                "scoping": {
                    "includes": {
                        "and": [
                            {
                                "simpleScopeTerm": {
                                    "comparator": "STARTS_WITH",
                                    "key": "OBJECT_KEY",
                                    "values": [PREFIX],
                                }
                            }
                        ]
                    }
                },
            },
        )
        return response["jobId"]

    def _wait_for(self, job: str) -> None:
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            response = self.macie.describe_classification_job(jobId=job)
            status = response["jobStatus"]
            if status == "COMPLETE":
                break
            if status not in {"RUNNING", "IDLE"}:
                message = f"Macie job {job} is {status}, so not every copy was read"
                raise NotVerifiedError(message)
            if time.monotonic() >= deadline:
                message = f"Macie job {job} is still running: look at it in the console"
                raise NotVerifiedError(message)
            time.sleep(self.poll_seconds)
        if response.get("lastRunErrorStatus", {}).get("code") == "ERROR":
            message = (
                f"Macie job {job} had errors: see log group "
                "/aws/macie/classificationjobs"
            )
            raise NotVerifiedError(message)

    def _findings_of(self, job: str) -> list[str]:
        pages = self.macie.get_paginator("list_findings").paginate(
            findingCriteria={
                "criterion": {"classificationDetails.jobId": {"eq": [job]}}
            }
        )
        ids = [finding for page in pages for finding in page["findingIds"]]
        lines: list[str] = []
        for some in batched(ids, _FINDINGS_PER_CALL, strict=False):
            for finding in self.macie.get_findings(findingIds=list(some))["findings"]:
                severity = finding.get("severity", {}).get("description", "")
                affected = finding.get("resourcesAffected", {})
                key = affected.get("s3Object", {}).get("key", "")
                lines.append(f"{severity}  {finding.get('type', '')}  {key}")
        return sorted(lines)

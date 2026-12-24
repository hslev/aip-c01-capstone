"""A one-time Macie job over the redacted copies proves that redaction works (#120)."""

import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from macie_checks.cli import main
from macie_checks.redacted_copies import PREFIX

from .conftest import INTAKE
from .macie_api import Finding
from .test_configure import IDENTIFIER, MANAGED

if TYPE_CHECKING:
    from types_boto3_s3 import S3Client

    from .macie_api import MacieApi

COPIES = ["redacted/claim-1/upload-1.txt", "redacted/claim-2/upload-2.txt"]
PERSONAL = "SensitiveData:S3Object/Personal"


@pytest.fixture(autouse=True)
def copies(s3: S3Client) -> None:
    """What an Eval Run leaves: originals and their redacted copies."""
    for key in [*COPIES, "claims/claim-1/upload-1.pdf"]:
        s3.put_object(Bucket=INTAKE, Key=key, Body=b"text")


def _verify(*, timeout: str = "20") -> int:
    return main(
        [
            "verify-redacted",
            f"--bucket={INTAKE}",
            f"--policy-number-identifier={IDENTIFIER}",
            "--poll-seconds=0",
            "--settle-seconds=0",
            f"--timeout-seconds={timeout}",
        ]
    )


def test_clean_copies_pass(macie: MacieApi, capsys: pytest.CaptureFixture[str]) -> None:
    """It says how many were read, so that an empty check can't look like a pass."""
    # Another job's finding: the originals hold personal data on purpose.
    macie.findings = [
        Finding(type=PERSONAL, severity="High", key="claims/a.pdf", job_id="job-0")
    ]

    assert _verify() == 0

    assert "2 redacted copies" in capsys.readouterr().out


def test_the_job_reads_only_the_redacted_copies_and_looks_for_exactly_our_data(
    macie: MacieApi,
) -> None:
    """The originals would always be found, and each GB read is billed."""
    _verify()

    [job] = macie.jobs
    assert job["jobType"] == "ONE_TIME"
    assert job["managedDataIdentifierSelector"] == "INCLUDE"
    assert set(job["managedDataIdentifierIds"]) == MANAGED
    assert job["customDataIdentifierIds"] == [IDENTIFIER]
    assert job["s3JobDefinition"] == {
        "bucketDefinitions": [{"accountId": "123456789012", "buckets": [INTAKE]}],
        "scoping": {
            "includes": {
                "and": [
                    {
                        "simpleScopeTerm": {
                            "comparator": "STARTS_WITH",
                            "key": "OBJECT_KEY",
                            "values": ["redacted/"],
                        }
                    }
                ]
            }
        },
    }


def test_every_finding_is_printed_with_type_severity_and_key_only(
    macie: MacieApi, capsys: pytest.CaptureFixture[str]
) -> None:
    """A finding also carries the account and its owner."""
    macie.findings = [
        Finding(type=PERSONAL, severity="High", key=f"redacted/claim-{n}/upload.txt")
        for n in range(3)
    ]

    assert _verify() == 1

    printed = capsys.readouterr().out
    for number in range(3):
        assert f"High  {PERSONAL}  redacted/claim-{number}/upload.txt" in printed
    assert "123456789012" not in printed
    assert "the-owner" not in printed


@pytest.mark.parametrize("status", ["CANCELLED", "PAUSED", "USER_PAUSED"])
def test_a_job_that_did_not_finish_is_not_a_pass(
    macie: MacieApi, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    """Pausing Macie cancels its jobs, and its monthly quota pauses them."""
    macie.job_statuses = ["RUNNING", status]

    assert _verify() == 1

    assert status in capsys.readouterr().err


def test_a_job_that_could_not_read_the_bucket_is_not_a_pass(macie: MacieApi) -> None:
    """Macie calls such a job complete."""
    macie.job_error = "ERROR"

    assert _verify() == 1


def test_a_job_that_takes_too_long_is_not_a_pass(
    macie: MacieApi, capsys: pytest.CaptureFixture[str]
) -> None:
    """The job goes on without us, so its id is worth printing."""
    macie.job_statuses = ["RUNNING"]

    assert _verify(timeout="0") == 1

    assert "job-1" in capsys.readouterr().err


def test_copies_deleted_meanwhile_are_not_a_pass(
    macie: MacieApi, s3: S3Client, capsys: pytest.CaptureFixture[str]
) -> None:
    """The daily sweep and the next Eval Run delete them, perhaps still unread."""
    macie.on_job = lambda: s3.delete_object(Bucket=INTAKE, Key=COPIES[0]) and None

    assert _verify() == 1

    assert "deleted" in capsys.readouterr().err


def test_with_no_copies_there_is_nothing_to_pass(macie: MacieApi, s3: S3Client) -> None:
    """After a sweep the check would otherwise prove redaction on nothing."""
    for key in COPIES:
        s3.delete_object(Bucket=INTAKE, Key=key)

    assert _verify() == 1

    assert macie.jobs == []


@pytest.mark.parametrize("session", ["PAUSED", "NOT_ENABLED"])
def test_without_a_running_macie_no_job_is_started(
    macie: MacieApi, session: str
) -> None:
    """Nothing would read the copies."""
    macie.session = session

    assert _verify() == 1

    assert macie.jobs == []


def test_the_stack_calls_the_folder_of_the_copies_the_same() -> None:
    """Otherwise the job would read nothing."""
    stack = Path(__file__).parents[5] / "infra/stacks/claims-handling/locals.tf"

    assert re.findall(r'redacted += "([^"]+)"', stack.read_text()) == [PREFIX]

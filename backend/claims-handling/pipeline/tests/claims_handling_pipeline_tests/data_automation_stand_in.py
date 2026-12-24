"""Bedrock Data Automation and Comprehend for Floci, which has neither.

A Lambda behind a function URL. It answers the three calls the pipeline makes and writes
a job's files where it was told to. The fields in ``bda_recorded`` come from a real job;
the page text and Comprehend's answer, in ``from_aws_docs``, were written by hand. The
job of a document that contains ``PlantedFailure`` fails, as if the service had a bad
day; Comprehend refuses the text of one that contains ``PlantedRedactionFailure``. A
Lambda rather than a server in the test, because Floci's containers can't reach the
test's process on every machine.

Runs in the plain Lambda runtime, so it may import only that: no package of ours.
"""

import base64
import json
import os
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config

_REFUSED = "PlantedRedactionFailure"
_ARN = "arn:aws:bedrock:us-east-1:000000000000:data-automation-invocation/"
_FILES = Path(__file__).parent


def handler(event: dict[str, Any], _context: object) -> dict[str, object]:
    """Say where Floci is, or answer one call of the service's API."""
    if "requestContext" not in event:
        return {"floci": os.environ["AWS_ENDPOINT_URL"]}
    headers = {name.lower(): value for name, value in event["headers"].items()}
    body = event["body"]
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body)
    request = json.loads(body)
    operation = headers["x-amz-target"].rpartition(".")[2]
    answer = _OPERATIONS[operation](request)
    return {
        "statusCode": 400 if "__type" in answer else 200,
        "headers": {"Content-Type": "application/x-amz-json-1.1"},
        "body": json.dumps(answer),
    }


def _start(request: dict[str, Any]) -> dict[str, object]:
    output = request["outputConfiguration"]["s3Uri"]
    bucket, _, prefix = output.removeprefix("s3://").partition("/")
    s3 = boto3.client("s3", config=Config(s3={"addressing_style": "path"}))
    source = request["inputConfiguration"]
    _, _, key = source["s3Uri"].removeprefix("s3://").partition("/")
    document = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    standard_output = json.loads((_FILES / "standard_output.json").read_text())
    if _REFUSED.encode() in document:
        standard_output["pages"][0]["representation"]["markdown"] += _REFUSED
    metadata = (_FILES / "job_metadata.json").read_text()
    metadata = metadata.replace("s3://BUCKET/OUTPUT_PREFIX", output)
    for key, content in (
        ("job_metadata.json", metadata),
        (
            "0/custom_output/0/result.json",
            (_FILES / "result.json").read_text(),
        ),
        ("0/standard_output/0/result.json", json.dumps(standard_output)),
    ):
        s3.put_object(
            Bucket=bucket, Key=f"{prefix}/JOB_ID/{key}", Body=content.encode()
        )
    status = "ServiceError" if b"PlantedFailure" in document else "Success"
    # The job's id carries what a real service would remember.
    job = base64.urlsafe_b64encode(f"{status} {output}".encode()).decode()
    return {"invocationArn": _ARN + job}


def _status(request: dict[str, Any]) -> dict[str, object]:
    job = base64.urlsafe_b64decode(request["invocationArn"].removeprefix(_ARN)).decode()
    status, _, output = job.partition(" ")
    if status != "Success":
        return {"status": status}
    return {
        "status": status,
        "jobDurationInSeconds": 7,
        "outputConfiguration": {"s3Uri": f"{output}/JOB_ID/job_metadata.json"},
    }


def _detect(request: dict[str, Any]) -> dict[str, Any]:
    if _REFUSED in request["Text"]:
        return {"__type": "InvalidRequestException", "Message": "planted"}
    return json.loads((_FILES / "detect_pii_entities.json").read_text())


_OPERATIONS = {
    "InvokeDataAutomationAsync": _start,
    "GetDataAutomationStatus": _status,
    "DetectPiiEntities": _detect,
}

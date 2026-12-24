"""Bedrock Data Automation for Floci, which has none: a Lambda behind a function URL.

It answers the two calls the pipeline makes and writes the files in ``bda_recorded``,
which come from a real job, where this one was told to. The job of a document that
contains ``PlantedFailure`` fails, as if the service had a bad day. A Lambda rather
than a server in the test, because Floci's containers can't reach the test's process on
every machine.

Runs in the plain Lambda runtime, so it may import only that: no package of ours.
"""

import base64
import json
import os
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config

_ARN = "arn:aws:bedrock:us-east-1:000000000000:data-automation-invocation/"
_RECORDED = Path(__file__).parent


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
        "statusCode": 200,
        "headers": {"Content-Type": "application/x-amz-json-1.1"},
        "body": json.dumps(answer),
    }


def _start(request: dict[str, Any]) -> dict[str, object]:
    output = request["outputConfiguration"]["s3Uri"]
    bucket, _, prefix = output.removeprefix("s3://").partition("/")
    s3 = boto3.client("s3", config=Config(s3={"addressing_style": "path"}))
    metadata = (_RECORDED / "job_metadata.json").read_text()
    metadata = metadata.replace("s3://BUCKET/OUTPUT_PREFIX", output)
    for key, content in (
        ("job_metadata.json", metadata),
        (
            "0/custom_output/0/result.json",
            (_RECORDED / "result.json").read_text(),
        ),
    ):
        s3.put_object(
            Bucket=bucket, Key=f"{prefix}/JOB_ID/{key}", Body=content.encode()
        )
    source = request["inputConfiguration"]
    _, _, key = source["s3Uri"].removeprefix("s3://").partition("/")
    document = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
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


_OPERATIONS = {
    "InvokeDataAutomationAsync": _start,
    "GetDataAutomationStatus": _status,
}

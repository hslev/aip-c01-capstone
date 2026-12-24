"""Bedrock Data Automation for Floci, which has none: a Lambda behind a function URL.

It answers the two calls the pipeline makes and writes the files in
``bda_documented_shape`` where the job was told to. They are built from the
documentation, not recorded; see the README there. A Lambda rather than a server in the
test, because Floci's containers can't reach the test's process on every machine.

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
_SHAPE = Path(__file__).parent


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
    metadata = (_SHAPE / "job_metadata.json").read_text()
    metadata = metadata.replace("s3://BUCKET/OUTPUT_PREFIX", output)
    for key, content in (
        ("job_metadata.json", metadata),
        (
            "0/custom_output/0/result.json",
            (_SHAPE / "result.json").read_text(),
        ),
    ):
        s3.put_object(
            Bucket=bucket, Key=f"{prefix}/JOB_ID/{key}", Body=content.encode()
        )
    # The job's id carries what a real service would remember.
    return {"invocationArn": _ARN + base64.urlsafe_b64encode(output.encode()).decode()}


def _status(request: dict[str, Any]) -> dict[str, object]:
    output = base64.urlsafe_b64decode(request["invocationArn"].removeprefix(_ARN))
    return {
        "status": "Success",
        "outputConfiguration": {"s3Uri": f"{output.decode()}/JOB_ID/job_metadata.json"},
    }


_OPERATIONS = {
    "InvokeDataAutomationAsync": _start,
    "GetDataAutomationStatus": _status,
}

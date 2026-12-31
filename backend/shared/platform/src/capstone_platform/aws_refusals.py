"""What a log line may say about an AWS call that was refused."""

import re

from botocore.exceptions import ClientError

# IAM's wording when no policy allows a call. Only Bedrock's ARNs: they hold ids,
# while an S3 ARN holds an object's key.
_DENIED_RESOURCE = re.compile(
    r"is not authorized to perform: .* on resource: (arn:[\w-]+:bedrock:[\w:/.-]+)"
)


def refusal_fields(error: BaseException) -> dict[str, str]:
    """Name the AWS refusal behind ``error``, for ``extra``; empty if there is none.

    AWS's message is free text, so it stays out. Of it only the Bedrock resource that
    IAM denied is kept: a missing permission names one, a blocked account doesn't.
    """
    cause: BaseException | None = error
    while cause is not None and not isinstance(cause, ClientError):
        cause = cause.__cause__
    if cause is None:
        return {}
    refused = cause.response.get("Error", {})
    denied = _DENIED_RESOURCE.search(refused.get("Message", ""))
    found = {
        "aws_error_code": refused.get("Code"),
        "aws_request_id": cause.response.get("ResponseMetadata", {}).get("RequestId"),
        "aws_denied_resource": None if denied is None else denied[1],
    }
    return {name: value for name, value in found.items() if value is not None}

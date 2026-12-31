"""What every suite needs of AWS: the stacks' parameters, and errors fit to publish."""

from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

from evals.collect import SiteError

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient

PROJECT = "aip-c01-capstone"


def parameter(ssm: SSMClient, environment: str, key: str) -> str:
    """The value a stack published.

    Raises:
        SiteError: it is missing, or AWS refused to give it.
    """
    name = f"/{PROJECT}/{environment}/{key}"
    try:
        found = ssm.get_parameter(Name=name, WithDecryption=True)
    except (BotoCoreError, ClientError) as error:
        message = f"{name} can't be read: {reason(error)}"
        raise SiteError(message) from error
    return found["Parameter"].get("Value", "")


def reason(error: BotoCoreError | ClientError) -> str:
    """Only what kind of error it is."""
    # AWS's own text may name the account, and CI publishes the recordings.
    if isinstance(error, ClientError):
        return error.response["Error"].get("Code", "unknown")
    return type(error).__name__

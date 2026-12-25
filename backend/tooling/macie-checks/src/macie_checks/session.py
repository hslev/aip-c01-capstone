"""Whether Macie is on, and what we make it look for."""

from typing import TYPE_CHECKING, Literal

from botocore.exceptions import ClientError

if TYPE_CHECKING:
    from types_boto3_macie2 import Macie2Client

# Names, addresses, phone numbers and bank accounts aren't in Macie's default set.
# A Social Security number counts only near a keyword such as "SSN".
MANAGED_IDENTIFIERS = frozenset(
    {
        "NAME",
        "ADDRESS",
        "PHONE_NUMBER",
        "BANK_ACCOUNT_NUMBER",
        "USA_SOCIAL_SECURITY_NUMBER",
    }
)


def session_status(
    macie: Macie2Client,
) -> Literal["ENABLED", "PAUSED", "NOT_ENABLED"]:
    """Whether Macie is on in this account and AWS Region."""
    try:
        return macie.get_macie_session()["status"]
    except ClientError as error:
        # A missing right has the same error code.
        if "Macie is not enabled" in str(error):
            return "NOT_ENABLED"
        raise

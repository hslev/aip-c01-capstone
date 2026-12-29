"""The one composition root: settings in, the use case out."""

from typing import TYPE_CHECKING

import boto3

from persona_tokens.issue import IssuePersonaToken
from persona_tokens.sign_in import (
    CognitoStaff,
    SsmPasswords,
    connect_to_cognito,
    connect_to_ssm,
)

if TYPE_CHECKING:
    from persona_tokens.settings import Settings


def compose(settings: Settings) -> IssuePersonaToken:
    """Build both clients once per cold start."""
    session = boto3.session.Session(region_name=settings.region)
    return IssuePersonaToken(
        web_client_id=settings.web_client_id,
        persona_ids=settings.persona_ids,
        passwords=SsmPasswords(
            client=connect_to_ssm(session), prefix=settings.password_prefix
        ),
        staff=CognitoStaff(
            client=connect_to_cognito(session),
            user_pool_id=settings.user_pool_id,
            client_id=settings.machine_client_id,
        ),
    )

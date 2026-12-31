"""Staff users in the Cognito user pool the foundation stack owns."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types_boto3_cognito_idp import CognitoIdentityProviderClient
    from types_boto3_cognito_idp.type_defs import AttributeTypeTypeDef

# No staff role: its group is in infra/stacks/dev-tools, so it exists only in `dev`.
DEVELOPER = "developer"
# The others are the groups in infra/stacks/foundation/user_pool.tf.
ROLES = ("adjuster", "claims-supervisor", "analyst", "admin", DEVELOPER)


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffUser:
    """Who the user is, and the one role and Region that decide what they see."""

    username: str
    name: str
    role: str
    region: str
    # None for a user that only machines sign in as.
    email: str | None = None


class NotInvitableError(Exception):
    """The user can't be invited again; the message says what to do instead."""


class EmailTakenError(Exception):
    """Another user has the email, and it can sign in only one of them."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffDirectory:
    """Writes users so that a rerun repairs or changes them, never duplicates them."""

    cognito: CognitoIdentityProviderClient
    user_pool_id: str

    def save(self, user: StaffUser, *, invite: bool) -> bool:
        """Create the user, or bring an existing one in line; True if created.

        Cognito emails an invited new user a temporary password. An existing
        user keeps their password. Role and Region reach the user's
        tokens at their next refresh, within an hour.

        Raises:
            EmailTakenError: another user has the email; nothing was changed.
        """
        attributes: list[AttributeTypeTypeDef] = [
            {"Name": "name", "Value": user.name},
            {"Name": "custom:region", "Value": user.region},
        ]
        if user.email is not None:
            attributes += [
                {"Name": "email", "Value": user.email},
                # Entered by an admin. Unverified, it could neither sign in nor
                # reset a password.
                {"Name": "email_verified", "Value": "true"},
            ]
        created = self._create(user, attributes, invite=invite)
        if not created:
            self._update(user, attributes)
        self._set_only_role(user)
        return created

    def resend_invitation(self, username: str) -> None:
        """Email a new temporary password to a user who has never signed in.

        Raises:
            NotInvitableError: there is no such user, or they have a password.
        """
        try:
            user = self.cognito.admin_get_user(
                UserPoolId=self.user_pool_id, Username=username
            )
        except self.cognito.exceptions.UserNotFoundException as error:
            message = f"{username} doesn't exist: create them with users:create"
            raise NotInvitableError(message) from error
        if user["UserStatus"] != "FORCE_CHANGE_PASSWORD":
            message = (
                f"{username} has already chosen a password:"
                " they can use Forgot password on the sign-in page"
            )
            raise NotInvitableError(message)
        self.cognito.admin_create_user(
            UserPoolId=self.user_pool_id,
            Username=username,
            MessageAction="RESEND",
            DesiredDeliveryMediums=["EMAIL"],
        )

    def set_password(self, username: str, password: str) -> None:
        """Give the user a permanent password, so sign-in raises no challenge."""
        self.cognito.admin_set_user_password(
            UserPoolId=self.user_pool_id,
            Username=username,
            Password=password,
            Permanent=True,
        )

    def _create(
        self, user: StaffUser, attributes: list[AttributeTypeTypeDef], *, invite: bool
    ) -> bool:
        """False if the username or the email is taken; Cognito doesn't say which."""
        try:
            if invite:
                self.cognito.admin_create_user(
                    UserPoolId=self.user_pool_id,
                    Username=user.username,
                    UserAttributes=attributes,
                    DesiredDeliveryMediums=["EMAIL"],
                )
            else:
                self.cognito.admin_create_user(
                    UserPoolId=self.user_pool_id,
                    Username=user.username,
                    UserAttributes=attributes,
                    MessageAction="SUPPRESS",
                )
        except (
            self.cognito.exceptions.UsernameExistsException,
            # AWS documents this one for a taken email, but not in the list of errors.
            self.cognito.exceptions.AliasExistsException,
        ):
            return False
        return True

    def _update(self, user: StaffUser, attributes: list[AttributeTypeTypeDef]) -> None:
        """Change a user that `_create` didn't create."""
        try:
            self.cognito.admin_update_user_attributes(
                UserPoolId=self.user_pool_id,
                Username=user.username,
                UserAttributes=attributes,
            )
        except (
            # The username is free, so what `_create` found taken was the email.
            self.cognito.exceptions.UserNotFoundException,
            self.cognito.exceptions.AliasExistsException,
        ) as error:
            message = (
                "that email already belongs to another user:"
                " use a different one, for example a +dev address"
            )
            raise EmailTakenError(message) from error

    def _set_only_role(self, user: StaffUser) -> None:
        """Leave every other group first, so the user never holds two roles."""
        pages = self.cognito.get_paginator("admin_list_groups_for_user").paginate(
            UserPoolId=self.user_pool_id, Username=user.username
        )
        for group in [group for page in pages for group in page["Groups"]]:
            name = group.get("GroupName")
            if name is not None and name != user.role:
                self.cognito.admin_remove_user_from_group(
                    UserPoolId=self.user_pool_id,
                    Username=user.username,
                    GroupName=name,
                )
        self.cognito.admin_add_user_to_group(
            UserPoolId=self.user_pool_id, Username=user.username, GroupName=user.role
        )

"""An email address signs in one user only, so a second user can't have it."""

from typing import TYPE_CHECKING

import pytest
from moto.cognitoidp.exceptions import AliasExistsException, UsernameExistsException
from moto.cognitoidp.models import CognitoIdpBackend

from staff_users.cli import main

from .user_pool import Pool, deploy_pool

if TYPE_CHECKING:
    from collections.abc import Callable

    from moto.cognitoidp.models import CognitoIdpUser

pytestmark = pytest.mark.usefixtures("moto")

_CLEAR_MESSAGE = (
    "that email already belongs to another user:"
    " use a different one, for example a +dev address\n"
)


def _refuse_taken_emails(
    monkeypatch: pytest.MonkeyPatch, *, on_create: Callable[[], Exception]
) -> None:
    """Give moto the check it lacks: with an email alias, it lets two users share one.

    The moto server runs in this process, so the patch reaches it.
    """
    create = CognitoIdpBackend.admin_create_user
    update = CognitoIdpBackend.admin_update_user_attributes

    def taken(
        backend: CognitoIdpBackend,
        pool_id: str,
        username: str,
        attributes: list[dict[str, str]],
    ) -> bool:
        emails = {a["Value"] for a in attributes if a["Name"] == "email"}
        return any(
            user.username != username and user.attribute_lookup.get("email") in emails
            for user in backend.describe_user_pool(pool_id).users.values()
        )

    def checked_create(  # noqa: PLR0913, PLR0917 -- moto's own signature (expires 2027-12-31)
        self: CognitoIdpBackend,
        user_pool_id: str,
        username: str,
        message_action: str,
        temporary_password: str,
        attributes: list[dict[str, str]],
    ) -> CognitoIdpUser:
        if taken(self, user_pool_id, username, attributes):
            raise on_create()
        return create(
            self, user_pool_id, username, message_action, temporary_password, attributes
        )

    def checked_update(
        self: CognitoIdpBackend,
        user_pool_id: str,
        username: str,
        attributes: list[dict[str, str]],
    ) -> None:
        self.admin_get_user(user_pool_id, username)
        if taken(self, user_pool_id, username, attributes):
            raise AliasExistsException
        update(self, user_pool_id, username, attributes)

    monkeypatch.setattr(CognitoIdpBackend, "admin_create_user", checked_create)
    monkeypatch.setattr(
        CognitoIdpBackend, "admin_update_user_attributes", checked_update
    )


def _username_exists() -> Exception:
    return UsernameExistsException("User account already exists")


@pytest.fixture(
    params=[
        # What the pool answered when this went wrong, and the only one of the two in
        # the API reference's list of AdminCreateUser's errors.
        pytest.param(_username_exists, id="username-exists"),
        # What the same page promises under ForceAliasCreation.
        pytest.param(AliasExistsException, id="alias-exists"),
    ]
)
def pool(
    moto: str, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Pool:
    """The deployed user pool, with one Adjuster, that refuses a taken email."""
    assert moto
    _refuse_taken_emails(monkeypatch, on_create=request.param)
    pool = deploy_pool()
    assert _create("ada", email="ada@example.com") == 0
    return pool


def _create(username: str, *, email: str, role: str = "adjuster") -> int:
    return main(
        [
            "create",
            f"--username={username}",
            f"--email={email}",
            "--name=Ada",
            f"--role={role}",
            "--region=TX",
        ]
    )


def _everyone(pool: Pool) -> dict[str, tuple[dict[str, str], list[str]]]:
    users = pool.cognito.list_users(UserPoolId=pool.pool_id)["Users"]
    names = [user["Username"] for user in users]
    return {n: (dict(pool.attributes_of(n)), pool.roles_of(n)) for n in names}


def test_a_new_user_cannot_have_another_users_email(
    pool: Pool, capsys: pytest.CaptureFixture[str]
) -> None:
    """Cognito's own answer, "User does not exist", hides what to change."""
    before = _everyone(pool)

    assert _create("ada-dev", email="ada@example.com", role="developer") == 1

    assert capsys.readouterr().err == _CLEAR_MESSAGE
    assert _everyone(pool) == before


def test_an_existing_user_cannot_take_another_users_email(
    pool: Pool, capsys: pytest.CaptureFixture[str]
) -> None:
    """The refusal must come before the role changes, or it is only half refused."""
    assert _create("grace", email="grace@example.com") == 0
    before = _everyone(pool)

    assert _create("grace", email="ada@example.com", role="analyst") == 1

    assert capsys.readouterr().err == _CLEAR_MESSAGE
    assert _everyone(pool) == before


def test_a_user_keeps_their_own_email_when_changed(pool: Pool) -> None:
    """Their own address is taken too, and must not stop a new role."""
    assert _create("ada", email="ada@example.com", role="analyst") == 0

    assert pool.roles_of("ada") == ["analyst"]

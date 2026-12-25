"""An admin sends a new temporary password to a user who never got in."""

import secrets

import pytest

from staff_users.cli import main

from .user_pool import Pool, deploy_pool

pytestmark = pytest.mark.usefixtures("moto")


@pytest.fixture
def pool(moto: str) -> Pool:
    """The deployed user pool, with one invited Adjuster."""
    assert moto
    pool = deploy_pool()
    pool.cognito.admin_create_user(UserPoolId=pool.pool_id, Username="ada")
    return pool


def _resend(username: str) -> int:
    return main(["resend-invitation", f"--username={username}"])


def _status_of(pool: Pool, username: str) -> str:
    user = pool.cognito.admin_get_user(Username=username, UserPoolId=pool.pool_id)
    return user["UserStatus"]


def test_a_user_who_never_signed_in_is_invited_again(
    pool: Pool, capsys: pytest.CaptureFixture[str]
) -> None:
    """Forgot password can't help them, so without this only the console could."""
    assert _resend("ada") == 0

    assert _status_of(pool, "ada") == "FORCE_CHANGE_PASSWORD"
    assert "emailed ada a new temporary password" in capsys.readouterr().out


def test_a_user_with_a_password_of_their_own_keeps_it(
    pool: Pool, capsys: pytest.CaptureFixture[str]
) -> None:
    """They can reset it themselves, and no admin should be able to do it by mistake."""
    pool.cognito.admin_set_user_password(
        UserPoolId=pool.pool_id,
        Username="ada",
        Password=f"{secrets.token_urlsafe(32)}aA1-",
        Permanent=True,
    )

    assert _resend("ada") == 1

    assert _status_of(pool, "ada") == "CONFIRMED"
    assert "Forgot password" in capsys.readouterr().err


def test_an_unknown_user_is_named_as_the_problem(
    pool: Pool, capsys: pytest.CaptureFixture[str]
) -> None:
    """A typo must not look like an email on its way."""
    assert pool.pool_id

    assert _resend("adda") == 1

    assert "adda doesn't exist" in capsys.readouterr().err

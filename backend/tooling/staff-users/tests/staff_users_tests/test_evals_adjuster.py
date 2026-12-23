"""The `evals-adjuster` user that evals and `cloud` tests sign in as (#108)."""

import pytest

from staff_users.cli import main

from .user_pool import Pool, deploy_pool

PASSWORD_PARAMETER = "/aip-c01-capstone/dev/evals/adjuster-password"  # noqa: S105 -- a parameter name, not a password (expires 2027-12-31)


@pytest.fixture
def pool(moto: str) -> Pool:
    """The deployed user pool, empty."""
    assert moto
    return deploy_pool()


def _sign_in(pool: Pool) -> bool:
    password = pool.ssm.get_parameter(Name=PASSWORD_PARAMETER, WithDecryption=True)
    response = pool.cognito.admin_initiate_auth(
        UserPoolId=pool.pool_id,
        ClientId=pool.client_id,
        AuthFlow="ADMIN_USER_PASSWORD_AUTH",
        AuthParameters={
            "USERNAME": "evals-adjuster",
            "PASSWORD": password["Parameter"].get("Value", ""),
        },
    )
    # A challenge instead of tokens would mean the password is still temporary.
    return "IdToken" in response.get("AuthenticationResult", {})


def test_it_signs_in_with_the_stored_password_as_an_ordinary_adjuster(
    pool: Pool,
) -> None:
    """Machines take the same path as staff, so they see what an Adjuster sees."""
    assert main(["evals-adjuster"]) == 0

    assert _sign_in(pool)
    assert pool.roles_of("evals-adjuster") == ["adjuster"]


def test_the_password_is_encrypted_at_rest_and_never_printed(
    pool: Pool, capsys: pytest.CaptureFixture[str]
) -> None:
    """Terminal scrollback and CI logs outlive the password."""
    main(["evals-adjuster"])

    parameter = pool.ssm.get_parameter(Name=PASSWORD_PARAMETER, WithDecryption=True)
    assert parameter["Parameter"].get("Type") == "SecureString"
    printed = capsys.readouterr()
    assert parameter["Parameter"].get("Value", "") not in printed.out + printed.err


def test_running_it_again_replaces_the_password(pool: Pool) -> None:
    """The one way to rotate a leaked password, and to repair a half-finished run."""
    main(["evals-adjuster"])
    first = pool.ssm.get_parameter(Name=PASSWORD_PARAMETER, WithDecryption=True)

    assert main(["evals-adjuster"]) == 0

    second = pool.ssm.get_parameter(Name=PASSWORD_PARAMETER, WithDecryption=True)
    assert first["Parameter"].get("Value") != second["Parameter"].get("Value")
    assert _sign_in(pool)

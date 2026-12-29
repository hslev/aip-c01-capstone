"""The Personas' own test users, which only the token service signs in as (#144)."""

import logging

import pytest

from staff_users.cli import main

from .user_pool import Pool, deploy_pool

# Written out from the spec (#141), not read from the Persona file: these names and
# parameters are what the sweeper and the token service rely on.
PERSONAS = {
    "persona-adjuster-fl": ("Adjuster (FL)", "adjuster", "FL"),
    "persona-adjuster-tx": ("Adjuster (TX)", "adjuster", "TX"),
    "persona-supervisor-fl": ("Claims Supervisor (FL)", "claims-supervisor", "FL"),
    "persona-analyst": ("Analyst", "analyst", "FL"),
    "persona-admin": ("Admin", "admin", "FL"),
}


@pytest.fixture
def pool(moto: str) -> Pool:
    """The deployed user pool, empty."""
    assert moto
    return deploy_pool()


def _password(pool: Pool, username: str) -> str:
    persona_id = username.removeprefix("persona-")
    response = pool.ssm.get_parameter(
        Name=f"/aip-c01-capstone/dev/personas/{persona_id}/password",
        WithDecryption=True,
    )
    assert response["Parameter"].get("Type") == "SecureString"
    return response["Parameter"].get("Value", "")


def _passwords(pool: Pool) -> dict[str, str]:
    return {username: _password(pool, username) for username in PERSONAS}


def _signs_in(pool: Pool, username: str) -> bool:
    response = pool.cognito.admin_initiate_auth(
        UserPoolId=pool.pool_id,
        ClientId=pool.client_id,
        AuthFlow="ADMIN_USER_PASSWORD_AUTH",
        AuthParameters={"USERNAME": username, "PASSWORD": _password(pool, username)},
    )
    # A challenge instead of tokens would mean the password is still temporary.
    return "IdToken" in response.get("AuthenticationResult", {})


def test_every_persona_gets_a_user_with_its_name_role_and_region(pool: Pool) -> None:
    """The real APIs judge the user, so it must be who the Dev Panel says it is."""
    assert main(["personas"]) == 0

    users = pool.cognito.list_users(UserPoolId=pool.pool_id)["Users"]
    assert {user.get("Username") for user in users} == set(PERSONAS)
    for username, (name, role, region) in PERSONAS.items():
        assert pool.roles_of(username) == [role]
        assert pool.attributes_of(username) == {
            "name": name,
            "custom:region": region,
            "email": f"{username}@example.com",
            "email_verified": "true",
        }


def test_every_persona_signs_in_with_its_stored_password(pool: Pool) -> None:
    """The token service has nothing but the parameter to sign in with."""
    main(["personas"])

    assert [username for username in PERSONAS if _signs_in(pool, username)] == list(
        PERSONAS
    )
    assert len(set(_passwords(pool).values())) == len(PERSONAS)


def test_running_it_outside_dev_changes_nothing(
    pool: Pool, capsys: pytest.CaptureFixture[str]
) -> None:
    """A Persona's user in `prod` would be a way in that no real person owns."""
    pool.ssm.put_parameter(
        Name="/aip-c01-capstone/prod/foundation/user-pool-id",
        Value=pool.pool_id,
        Type="String",
    )

    assert main(["--environment=prod", "personas"]) == 1

    assert pool.cognito.list_users(UserPoolId=pool.pool_id)["Users"] == []
    assert "runs only in dev, not in prod" in capsys.readouterr().err


def test_running_it_again_repairs_the_users_and_replaces_every_password(
    pool: Pool,
) -> None:
    """The one command for a leaked password, a changed Persona and a deleted user."""
    main(["personas"])
    leaked = _passwords(pool)
    main(
        [
            "create",
            "--username=persona-adjuster-tx",
            "--email=someone@example.com",
            "--name=Someone",
            "--role=admin",
            "--region=PR",
        ]
    )
    pool.cognito.admin_delete_user(UserPoolId=pool.pool_id, Username="persona-analyst")

    assert main(["personas"]) == 0

    assert pool.roles_of("persona-adjuster-tx") == ["adjuster"]
    assert pool.attributes_of("persona-adjuster-tx") == {
        "name": "Adjuster (TX)",
        "custom:region": "TX",
        "email": "persona-adjuster-tx@example.com",
        "email_verified": "true",
    }
    assert pool.roles_of("persona-analyst") == ["analyst"]
    assert not set(leaked.values()) & set(_passwords(pool).values())
    assert all(_signs_in(pool, username) for username in PERSONAS)


def test_nobody_is_emailed(pool: Pool, caplog: pytest.LogCaptureFixture) -> None:
    """Mail to an address that can't exist bounces, and bounces count against us."""
    assert pool.pool_id

    # The command makes its own client, so its requests are read from botocore's log.
    with caplog.at_level(logging.DEBUG, logger="botocore.endpoint"):
        main(["personas"])

    creations = [
        message
        for message in caplog.messages
        if message.startswith("Making request for OperationModel(name=AdminCreateUser)")
    ]
    assert len(creations) == len(PERSONAS)
    assert all('"MessageAction": "SUPPRESS"' in creation for creation in creations)


def test_no_password_is_printed(pool: Pool, capsys: pytest.CaptureFixture[str]) -> None:
    """Terminal scrollback outlives the passwords, and nobody should ever see one."""
    main(["personas"])

    printed = capsys.readouterr()
    for password in _passwords(pool).values():
        assert password not in printed.out + printed.err

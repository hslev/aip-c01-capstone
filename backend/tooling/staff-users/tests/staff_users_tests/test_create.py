"""An admin creates staff users with exactly one role and a Region (#108)."""

import pytest

from staff_users.cli import main

from .user_pool import Pool, deploy_pool

pytestmark = pytest.mark.usefixtures("moto")


@pytest.fixture
def pool(moto: str) -> Pool:
    """The deployed user pool, empty."""
    assert moto
    return deploy_pool()


def _create(
    *, role: str = "adjuster", region: str = "TX", environment: str = "dev"
) -> int:
    return main(
        [
            f"--environment={environment}",
            "create",
            "--username=ada",
            "--email=ada@example.com",
            "--name=Ada Adjuster",
            f"--role={role}",
            f"--region={region}",
        ]
    )


def test_a_new_user_has_the_given_role_and_region(pool: Pool) -> None:
    """The APIs read both from the token, so both must be on the user from the start."""
    assert _create() == 0

    assert pool.roles_of("ada") == ["adjuster"]
    assert pool.attributes_of("ada") == {
        "email": "ada@example.com",
        # Unverified, the address could neither sign in nor reset a password.
        "email_verified": "true",
        "name": "Ada Adjuster",
        "custom:region": "TX",
    }


def test_a_new_user_must_choose_their_own_password(pool: Pool) -> None:
    """The admin never knows a password anyone keeps using."""
    _create()

    user = pool.cognito.admin_get_user(Username="ada", UserPoolId=pool.pool_id)
    assert user["UserStatus"] == "FORCE_CHANGE_PASSWORD"


def test_running_it_again_moves_the_user_to_the_new_role_and_region(pool: Pool) -> None:
    """Cognito allows many groups per user; a second one would widen their access."""
    _create()

    assert _create(role="claims-supervisor", region="PR") == 0

    assert pool.roles_of("ada") == ["claims-supervisor"]
    assert pool.attributes_of("ada")["custom:region"] == "PR"


def test_a_developer_has_no_staff_role(pool: Pool) -> None:
    """They get one only by becoming a Persona, so the APIs refuse them until then."""
    _create(role="adjuster")

    assert _create(role="developer") == 0

    assert pool.roles_of("ada") == ["developer"]


def test_a_developer_is_never_created_outside_dev(
    pool: Pool, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only `dev` has the group and the service; the name must not even be tried."""
    pool.publish_as("prod")

    assert _create(role="developer", environment="prod") == 1

    assert pool.cognito.list_users(UserPoolId=pool.pool_id)["Users"] == []
    assert "runs only in dev, not in prod" in capsys.readouterr().err


def test_staff_are_created_in_any_environment(pool: Pool) -> None:
    """The refusal is about the role, not about the command."""
    pool.publish_as("prod")

    assert _create(role="adjuster", environment="prod") == 0

    assert pool.roles_of("ada") == ["adjuster"]


@pytest.mark.parametrize(
    ("role", "region"),
    [("superuser", "TX"), ("adjuster", "Texas"), ("adjuster", "tx"), ("adjuster", "")],
)
def test_an_unknown_role_or_region_creates_nobody(
    pool: Pool, role: str, region: str
) -> None:
    """Cognito stores any Region text, so a typo would go unnoticed."""
    with pytest.raises(SystemExit):
        _create(role=role, region=region)

    assert pool.cognito.list_users(UserPoolId=pool.pool_id)["Users"] == []


def test_without_the_foundation_stack_it_says_what_is_missing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The likeliest first failure must name the fix, not show a traceback."""
    assert _create() == 1

    assert "foundation" in capsys.readouterr().err

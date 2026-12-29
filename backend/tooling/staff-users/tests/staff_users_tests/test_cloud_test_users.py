"""The users besides the evals Adjuster that `cloud` tests sign in as (#109, #145)."""

import pytest

from staff_users.cli import main
from staff_users.directory import StaffDirectory, StaffUser

from .user_pool import Pool, deploy_pool

SECOND_ADJUSTER = ("test-second-adjuster", "evals/second-adjuster-password")
ANALYST = ("test-analyst", "evals/analyst-password")
DEVELOPER = ("test-developer", "evals/developer-password")


@pytest.fixture
def pool(moto: str) -> Pool:
    """The deployed user pool, empty."""
    assert moto
    return deploy_pool()


def _password(pool: Pool, key: str) -> str:
    response = pool.ssm.get_parameter(
        Name=f"/aip-c01-capstone/dev/{key}", WithDecryption=True
    )
    assert response["Parameter"].get("Type") == "SecureString"
    return response["Parameter"].get("Value", "")


@pytest.mark.parametrize(
    ("user", "role"),
    [(SECOND_ADJUSTER, "adjuster"), (ANALYST, "analyst"), (DEVELOPER, "developer")],
)
def test_each_signs_in_with_its_stored_password_and_its_one_role(
    pool: Pool, user: tuple[str, str], role: str
) -> None:
    """The live isolation tests prove nothing if either user has the wrong role."""
    username, key = user

    assert main(["cloud-test-users"]) == 0

    response = pool.cognito.admin_initiate_auth(
        UserPoolId=pool.pool_id,
        ClientId=pool.client_id,
        AuthFlow="ADMIN_USER_PASSWORD_AUTH",
        AuthParameters={"USERNAME": username, "PASSWORD": _password(pool, key)},
    )
    assert "IdToken" in response.get("AuthenticationResult", {})
    assert pool.roles_of(username) == [role]


@pytest.mark.parametrize("username", [SECOND_ADJUSTER[0], ANALYST[0], DEVELOPER[0]])
def test_each_is_plainly_a_test_user_nobody_can_be_mailed_as(
    pool: Pool, username: str
) -> None:
    """In the pool and the app they sit next to real staff."""
    main(["cloud-test-users"])

    attributes = pool.attributes_of(username)
    assert attributes["name"].startswith("Test ")
    assert attributes["email"] == f"{username}@example.com"


def test_outside_dev_nobody_is_created(
    pool: Pool, capsys: pytest.CaptureFixture[str]
) -> None:
    """One of them is a developer, who may exist nowhere else."""
    pool.publish_as("prod")

    assert main(["--environment=prod", "cloud-test-users"]) == 1

    assert pool.cognito.list_users(UserPoolId=pool.pool_id)["Users"] == []
    assert "runs only in dev, not in prod" in capsys.readouterr().err


def test_no_password_is_printed(pool: Pool, capsys: pytest.CaptureFixture[str]) -> None:
    """Terminal scrollback and CI logs outlive the passwords."""
    main(["cloud-test-users"])

    printed = capsys.readouterr()
    for _, key in (SECOND_ADJUSTER, ANALYST, DEVELOPER):
        assert _password(pool, key) not in printed.out + printed.err


@pytest.mark.parametrize("invite", [True, False])
def test_only_an_invited_user_is_emailed(pool: Pool, *, invite: bool) -> None:
    """Mail to an address that can't exist bounces, and bounces count against us."""
    sent: list[dict[str, object]] = []
    pool.cognito.meta.events.register(
        "provide-client-params.cognito-identity-provider.AdminCreateUser",
        lambda params, **_: sent.append(params),
    )
    user = StaffUser(
        username="ada",
        name="Ada",
        role="analyst",
        region="TX",
        email="ada@example.com",
    )

    StaffDirectory(cognito=pool.cognito, user_pool_id=pool.pool_id).save(
        user, invite=invite
    )

    assert [params.get("MessageAction") != "SUPPRESS" for params in sent] == [invite]

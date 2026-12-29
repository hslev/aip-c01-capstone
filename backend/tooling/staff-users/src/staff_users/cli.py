"""``staff-users``: create staff users, and the users tests and evals sign in as.

Run it as ``mise run //infra:users:create``, ``//infra:users:resend-invitation``,
``//infra:users:evals-adjuster``, ``//infra:users:cloud-test-users`` or
``//infra:users:personas``.
Needs the applied foundation stack and credentials that may manage the user pool
(the owner's SSO role). A developer also needs the applied dev-tools stack, which has
their group.
"""

import argparse
import secrets
import sys
from typing import TYPE_CHECKING

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from staff_users.directory import (
    ROLES,
    NotInvitableError,
    StaffDirectory,
    StaffUser,
)
from staff_users.personas import persona_users
from staff_users.regions import REGIONS

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient

# Each user a machine signs in as, and where its password is kept below
# /<project>/<environment>/. The sweeper deletes the Claims of the users that
# claims-handling's TEST_USERNAMES names: add a new one there too.
_EVALS_ADJUSTER = (
    StaffUser(
        username="evals-adjuster", name="Evals Adjuster", role="adjuster", region="FL"
    ),
    "evals/adjuster-password",
)
# example.com is reserved (RFC 2606), so no mail to these can ever reach a person.
_CLOUD_TEST_USERS = (
    (
        StaffUser(
            username="test-second-adjuster",
            name="Test Second Adjuster",
            role="adjuster",
            region="TX",
            email="test-second-adjuster@example.com",
        ),
        "evals/second-adjuster-password",
    ),
    (
        StaffUser(
            username="test-analyst",
            name="Test Analyst",
            role="analyst",
            region="FL",
            email="test-analyst@example.com",
        ),
        "evals/analyst-password",
    ),
    # Last, so that the others are ready even where the dev-tools stack, which has
    # the `developer` group, isn't applied yet.
    (
        StaffUser(
            username="test-developer",
            name="Test Developer",
            role="developer",
            region="FL",
            email="test-developer@example.com",
        ),
        "evals/developer-password",
    ),
)

# Personas exist for developers, and one of the cloud tests' users is a developer:
# neither may ever exist anywhere else.
_ONLY_IN_DEV = frozenset({"cloud-test-users", "personas"})


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="staff-users", description=__doc__)
    parser.add_argument("--project", default="aip-c01-capstone")
    parser.add_argument("--environment", default="dev")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser(
        "create", help="create a staff user, or change an existing one's role or Region"
    )
    create.add_argument("--username", required=True)
    create.add_argument("--email", required=True, help="where the invitation goes")
    create.add_argument("--name", required=True, help="shown in the app")
    create.add_argument(
        "--role", required=True, choices=ROLES, help="developer only in dev"
    )
    create.add_argument(
        "--region",
        required=True,
        choices=sorted(REGIONS),
        metavar="CODE",
        help="two-letter code of a US state, DC or a US territory",
    )

    resend = commands.add_parser(
        "resend-invitation",
        help="email a new temporary password to a user who has never signed in",
    )
    resend.add_argument("--username", required=True)

    commands.add_parser(
        "evals-adjuster",
        help="create the evals user, or give it a new password",
    )
    commands.add_parser(
        "cloud-test-users",
        help="create the second Adjuster, the Analyst and the developer that cloud"
        " tests sign in as, or give them new passwords; only in dev",
    )
    commands.add_parser(
        "personas",
        help="create or repair the test user of every Persona, and give all of them"
        " new passwords; only in dev",
    )
    return parser.parse_args(argv)


def _only_in_dev(arguments: argparse.Namespace) -> str | None:
    """What was asked for that may exist only in `dev`, if anything."""
    if arguments.command in _ONLY_IN_DEV:
        return f"{arguments.command}"
    if arguments.command == "create" and arguments.role == "developer":
        return "create --role developer"
    return None


def _new_password() -> str:
    # The suffix covers every character class the pool's password policy asks for.
    return f"{secrets.token_urlsafe(32)}aA1-"


def _machine_users(command: str) -> tuple[tuple[StaffUser, str], ...]:
    if command == "evals-adjuster":
        return (_EVALS_ADJUSTER,)
    if command == "cloud-test-users":
        return _CLOUD_TEST_USERS
    return persona_users()


def _run(arguments: argparse.Namespace, ssm: SSMClient, users: StaffDirectory) -> str:
    if arguments.command == "create":
        user = StaffUser(
            username=arguments.username,
            email=arguments.email,
            name=arguments.name,
            role=arguments.role,
            region=arguments.region,
        )
        if users.save(user, invite=True):
            return f"created {user.username}; Cognito emailed a temporary password"
        return f"updated {user.username}: {user.role}, {user.region}"

    if arguments.command == "resend-invitation":
        users.resend_invitation(arguments.username)
        return f"Cognito emailed {arguments.username} a new temporary password"

    prefix = f"/{arguments.project}/{arguments.environment}"
    done: list[str] = []
    for user, key in _machine_users(arguments.command):
        parameter = f"{prefix}/{key}"
        users.save(user, invite=False)
        password = _new_password()
        users.set_password(user.username, password)
        ssm.put_parameter(
            Name=parameter,
            Value=password,
            Type="SecureString",
            Overwrite=True,
            Description=f"Written by mise run //infra:users:{arguments.command}",
        )
        done.append(f"{user.username} is ready; its password is in {parameter}")
    return "\n".join(done)


def main(argv: list[str] | None = None) -> int:
    """Run one task and print what changed; 1 if we or AWS refused it."""
    arguments = _arguments(argv)
    only_in_dev = _only_in_dev(arguments)
    if only_in_dev is not None and arguments.environment != "dev":
        print(  # noqa: T201 -- CLI output (expires 2027-12-31)
            f"{only_in_dev} runs only in dev, not in {arguments.environment}",
            file=sys.stderr,
        )
        return 1
    session = boto3.session.Session()
    pool_parameter = (
        f"/{arguments.project}/{arguments.environment}/foundation/user-pool-id"
    )
    try:
        ssm = session.client("ssm")
        try:
            pool = ssm.get_parameter(Name=pool_parameter)["Parameter"]
        except ssm.exceptions.ParameterNotFound:
            print(  # noqa: T201 -- CLI output (expires 2027-12-31)
                f"{pool_parameter} doesn't exist: apply the foundation stack first",
                file=sys.stderr,
            )
            return 1
        users = StaffDirectory(
            cognito=session.client("cognito-idp"), user_pool_id=pool.get("Value", "")
        )
        done = _run(arguments, ssm, users)
    except (BotoCoreError, ClientError, NotInvitableError) as error:
        print(error, file=sys.stderr)  # noqa: T201 -- CLI output (expires 2027-12-31)
        return 1
    print(done)  # noqa: T201 -- CLI output (expires 2027-12-31)
    return 0

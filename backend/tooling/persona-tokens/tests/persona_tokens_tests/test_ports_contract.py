"""``Passwords`` and ``Staff`` behave the same in the fakes and on AWS.

One contract suite per port, run over the fake the handler tests use and over the real
adapter on moto, so a fake can't drift from its adapter.
"""

import base64
import json
import secrets
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, override

import boto3
import pytest

from persona_tokens.adapters import CognitoStaff, SsmPasswords
from persona_tokens.application import BusyError, NotSetUpError

from .fakes import InMemoryPasswords, InMemoryStaff

if TYPE_CHECKING:
    from persona_tokens.application import Passwords, Staff

# Nothing listens there, so the connection is refused.
_NOWHERE = "http://127.0.0.1:9"


def _password() -> str:
    # With every kind of character the pool asks for.
    return f"{secrets.token_urlsafe()}aA1-"


class PasswordsWorld(ABC):
    """Where the passwords are kept, plus ways to arrange it."""

    # Typed as the port, so ty proves both implementations satisfy it.
    port: Passwords

    @abstractmethod
    def store(self, persona_id: str, password: str) -> None:
        """Do what `users:personas` does for one Persona, on every run."""

    @abstractmethod
    def go_down(self) -> None:
        """Stop answering."""


class FakePasswordsWorld(PasswordsWorld):
    """The in-memory fake."""

    def __init__(self) -> None:
        """Start without any password."""
        self.fake = InMemoryPasswords()
        self.fake.stored.clear()
        self.port = self.fake

    @override
    def store(self, persona_id: str, password: str) -> None:
        self.fake.stored[persona_id] = password

    @override
    def go_down(self) -> None:
        self.fake.is_down = True


class MotoPasswordsWorld(PasswordsWorld):
    """The real adapter on a freshly reset moto."""

    def __init__(self) -> None:
        """Start without any parameter."""
        self.client = boto3.session.Session().client("ssm")
        self.port = SsmPasswords(client=self.client, prefix="/personas")

    @override
    def store(self, persona_id: str, password: str) -> None:
        self.client.put_parameter(
            Name=f"/personas/{persona_id}/password",
            Value=password,
            Type="SecureString",
            Overwrite=True,
        )

    @override
    def go_down(self) -> None:
        client = boto3.session.Session().client("ssm", endpoint_url=_NOWHERE)
        self.port = SsmPasswords(client=client, prefix="/personas")


class PasswordsContract:
    """The contract; subclasses supply the world."""

    @pytest.fixture
    def world(self) -> PasswordsWorld:
        """The implementation under test."""
        raise NotImplementedError

    async def test_a_password_is_the_one_stored_last(
        self, world: PasswordsWorld
    ) -> None:
        """`users:personas` replaces it while the function is running."""
        for password in (_password(), _password()):
            world.store("analyst", password)
            # Compared first: pytest would print both.
            same = await world.port.password_of("analyst") == password
            assert same

    async def test_a_persona_without_a_password_is_not_set_up(
        self, world: PasswordsWorld
    ) -> None:
        """`users:personas` hasn't run since this Persona was added."""
        world.store("analyst", _password())

        with pytest.raises(NotSetUpError) as caught:
            await world.port.password_of("admin")

        assert caught.value.dependency == "ssm"

    async def test_no_answer_is_worth_another_try(self, world: PasswordsWorld) -> None:
        """Nothing is wrong with the Persona, so there is nothing to repair."""
        world.store("analyst", _password())
        world.go_down()

        with pytest.raises(BusyError) as caught:
            await world.port.password_of("analyst")

        assert caught.value.dependency == "ssm"


class TestInMemoryPasswords(PasswordsContract):
    """The contract, on the fake."""

    @pytest.fixture
    @override
    def world(self) -> PasswordsWorld:
        return FakePasswordsWorld()


class TestSsmPasswords(PasswordsContract):
    """The contract, on SSM."""

    @pytest.fixture
    @override
    def world(self, moto: str) -> PasswordsWorld:
        assert moto
        return MotoPasswordsWorld()


class StaffWorld(ABC):
    """A user pool, plus ways to arrange it."""

    port: Staff

    @abstractmethod
    def add_user(
        self, username: str, *, password: str, temporary: bool = False
    ) -> None:
        """Create a user; one with a temporary password has to choose their own."""

    @abstractmethod
    def go_down(self) -> None:
        """Stop answering."""


class FakeStaffWorld(StaffWorld):
    """The in-memory fake."""

    def __init__(self) -> None:
        """Start without any user."""
        self.fake = InMemoryStaff()
        self.fake.passwords.clear()
        self.port = self.fake

    @override
    def add_user(
        self, username: str, *, password: str, temporary: bool = False
    ) -> None:
        self.fake.passwords[username] = password
        if temporary:
            self.fake.with_temporary_password.add(username)

    @override
    def go_down(self) -> None:
        self.fake.is_down = True


class MotoStaffWorld(StaffWorld):
    """The real adapter on a freshly reset moto."""

    def __init__(self) -> None:
        """Start with an empty pool and the client that machines sign in with."""
        self.client = boto3.session.Session().client("cognito-idp")
        self.pool_id = self.client.create_user_pool(PoolName="staff")["UserPool"]["Id"]
        client = self.client.create_user_pool_client(
            UserPoolId=self.pool_id,
            ClientName="machine",
            ExplicitAuthFlows=["ALLOW_ADMIN_USER_PASSWORD_AUTH"],
        )
        self.client_id = client["UserPoolClient"].get("ClientId", "")
        self.port = CognitoStaff(
            client=self.client, user_pool_id=self.pool_id, client_id=self.client_id
        )

    @override
    def add_user(
        self, username: str, *, password: str, temporary: bool = False
    ) -> None:
        self.client.admin_create_user(
            UserPoolId=self.pool_id, Username=username, MessageAction="SUPPRESS"
        )
        self.client.admin_set_user_password(
            UserPoolId=self.pool_id,
            Username=username,
            Password=password,
            Permanent=not temporary,
        )

    @override
    def go_down(self) -> None:
        client = boto3.session.Session().client("cognito-idp", endpoint_url=_NOWHERE)
        self.port = CognitoStaff(
            client=client, user_pool_id=self.pool_id, client_id=self.client_id
        )


class StaffContract:
    """The contract; subclasses supply the world.

    Not here: throttling and a 5xx. moto has neither on request, so they are in
    test_sign_in.py, stubbed.
    """

    @pytest.fixture
    def world(self) -> StaffWorld:
        """The implementation under test."""
        raise NotImplementedError

    async def test_the_token_names_the_user_and_its_own_expiry(
        self, world: StaffWorld
    ) -> None:
        """The site renews by this time; Cognito also tells another token's."""
        password = _password()
        world.add_user("persona-analyst", password=password)

        token = await world.port.token_of("persona-analyst", password=password)

        payload = token.id_token.split(".")[1]
        claims = json.loads(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )
        assert claims["cognito:username"] == "persona-analyst"
        assert claims["exp"] == token.expires_at.timestamp()

    async def test_a_wrong_password_is_not_set_up(self, world: StaffWorld) -> None:
        """Someone changed the user's password by hand, and the parameter stayed."""
        world.add_user("persona-analyst", password=_password())

        with pytest.raises(NotSetUpError) as caught:
            await world.port.token_of("persona-analyst", password=_password())

        assert caught.value.dependency == "cognito"

    async def test_a_missing_user_is_not_set_up(self, world: StaffWorld) -> None:
        """The same task repairs a deleted user."""
        with pytest.raises(NotSetUpError) as caught:
            await world.port.token_of("persona-analyst", password=_password())

        assert caught.value.dependency == "cognito"

    async def test_a_temporary_password_is_not_set_up(self, world: StaffWorld) -> None:
        """Cognito then answers with a challenge and no token."""
        password = _password()
        world.add_user("persona-analyst", password=password, temporary=True)

        with pytest.raises(NotSetUpError) as caught:
            await world.port.token_of("persona-analyst", password=password)

        assert caught.value.dependency == "cognito"

    async def test_no_answer_is_worth_another_try(self, world: StaffWorld) -> None:
        """Nothing is wrong with the Persona's user, so there is nothing to repair."""
        password = _password()
        world.add_user("persona-analyst", password=password)
        world.go_down()

        with pytest.raises(BusyError) as caught:
            await world.port.token_of("persona-analyst", password=password)

        assert caught.value.dependency == "cognito"


class TestInMemoryStaff(StaffContract):
    """The contract, on the fake."""

    @pytest.fixture
    @override
    def world(self) -> StaffWorld:
        return FakeStaffWorld()


class TestCognitoStaff(StaffContract):
    """The contract, on Cognito."""

    @pytest.fixture
    @override
    def world(self, moto: str) -> StaffWorld:
        assert moto
        return MotoStaffWorld()

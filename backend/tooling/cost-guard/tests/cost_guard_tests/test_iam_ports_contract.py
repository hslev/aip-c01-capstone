"""``RoleDirectory`` and ``DenyPolicy`` behave the same in the fake and on IAM.

One contract suite, run over the in-memory fake the use-case tests use and over
the real ``IamRoles`` adapter on moto, so the fake can't drift from the adapter.
"""

import asyncio
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, override

import boto3
import pytest

from cost_guard.adapters import IamRoles
from cost_guard.application import UpstreamError
from cost_guard.entrypoints import DEFAULT_POLICY_NAME

from .fakes import InMemoryIam
from .iam_roles import create_role, is_denied

if TYPE_CHECKING:
    from types_boto3_iam import IAMClient

    from cost_guard.application import DenyPolicy, RoleDirectory

PROJECT = "capstone"


class IamWorld(ABC):
    """An account the ports act on, plus ways to arrange and observe it."""

    ports: InMemoryIam | IamRoles

    @abstractmethod
    def add_role(self, name: str, *, project: str | None) -> None:
        """Create a role, tagged ``Project=<project>`` unless ``project`` is None."""

    @abstractmethod
    def broken_role(self) -> str:
        """A role name whose deny changes fail the way an IAM outage would."""

    @abstractmethod
    def is_denied(self, role: str) -> bool:
        """Whether ``role`` carries the deny."""

    # Typed as the ports, so ty proves both implementations satisfy them.
    @property
    def directory(self) -> RoleDirectory:
        """The ports as a ``RoleDirectory``."""
        return self.ports

    @property
    def deny(self) -> DenyPolicy:
        """The ports as a ``DenyPolicy``."""
        return self.ports


class FakeWorld(IamWorld):
    """The in-memory fake."""

    def __init__(self) -> None:
        """Start from an account with no roles."""
        self.fake = InMemoryIam(project_roles=[])
        self.ports = self.fake

    @override
    def add_role(self, name: str, *, project: str | None) -> None:
        if project == PROJECT:
            self.fake.project_roles.append(name)

    @override
    def broken_role(self) -> str:
        self.fake.failing.add("broken")
        return "broken"

    @override
    def is_denied(self, role: str) -> bool:
        return role in self.fake.denied


class MotoWorld(IamWorld):
    """The real adapter on a freshly reset moto."""

    def __init__(self) -> None:
        """Build the adapter the way ``compose`` does, minus the tuning."""
        self.client: IAMClient = boto3.session.Session().client("iam")
        self.ports = IamRoles(
            client=self.client,
            tag_key="Project",
            tag_value=PROJECT,
            policy_name=DEFAULT_POLICY_NAME,
            denied_tag_key="CostGuardDenied",
            limit=asyncio.Semaphore(2),
        )

    @override
    def add_role(self, name: str, *, project: str | None) -> None:
        create_role(
            self.client, name, tags={} if project is None else {"Project": project}
        )

    @override
    def broken_role(self) -> str:
        return "no-such-role"  # IAM rejects changes to a role that doesn't exist

    @override
    def is_denied(self, role: str) -> bool:
        return is_denied(self.client, role)


class IamPortsContract:
    """The contract; subclasses supply the world."""

    @pytest.fixture
    def world(self) -> IamWorld:
        """The implementation under test."""
        raise NotImplementedError

    async def test_lists_only_roles_tagged_with_this_project(
        self, world: IamWorld
    ) -> None:
        """Other projects' and untagged roles must never be denied."""
        world.add_role("claims-intake", project=PROJECT)
        world.add_role("portfolio-query", project=PROJECT)
        world.add_role("someone-else", project="other")
        world.add_role("untagged", project=None)

        roles = await world.directory.list_project_roles()

        assert sorted(roles) == ["claims-intake", "portfolio-query"]

    async def test_attach_twice_then_detach_twice_is_harmless(
        self, world: IamWorld
    ) -> None:
        """A redelivered alarm or a repeated reset must not fail."""
        world.add_role("claims-intake", project=PROJECT)

        await world.deny.attach("claims-intake")
        await world.deny.attach("claims-intake")
        assert world.is_denied("claims-intake")

        await world.deny.detach("claims-intake")
        await world.deny.detach("claims-intake")
        assert not world.is_denied("claims-intake")

    async def test_a_failed_change_is_an_upstream_error_naming_the_role(
        self, world: IamWorld
    ) -> None:
        """The use case collects failures per role, so the error must name it."""
        role = world.broken_role()

        with pytest.raises(UpstreamError) as caught:
            await world.deny.attach(role)

        assert caught.value.role == role


class TestInMemoryIam(IamPortsContract):
    """The fake honours the contract."""

    @pytest.fixture
    @override
    def world(self) -> IamWorld:
        return FakeWorld()


@pytest.mark.usefixtures("moto")
class TestIamRoles(IamPortsContract):
    """The adapter honours the contract on moto."""

    @pytest.fixture
    @override
    def world(self) -> IamWorld:
        return MotoWorld()

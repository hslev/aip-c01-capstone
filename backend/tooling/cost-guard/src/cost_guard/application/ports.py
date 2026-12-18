"""Ports: what the kill switch needs from IAM, and the error they raise."""

from dataclasses import dataclass
from typing import Protocol, override


@dataclass(kw_only=True)
class UpstreamError(Exception):
    """IAM failed to answer or to apply a change for one role.

    Carries IDs only (operation and role name), never response text.
    """

    dependency: str
    operation: str
    role: str | None = None

    @override
    def __str__(self) -> str:
        """Name the failing call and role."""
        target = f" for role {self.role}" if self.role is not None else ""
        return f"{self.dependency} {self.operation} failed{target}"


class RoleDirectory(Protocol):
    """Lists the IAM roles that belong to this project."""

    async def list_project_roles(self) -> list[str]:
        """Return the names of every role tagged with the project tag.

        Raises:
            UpstreamError: IAM could not be listed.
        """
        ...


class DenyPolicy(Protocol):
    """Attaches and detaches the deny-all policy on one role.

    Both calls are idempotent, so a redelivered alarm or a repeated reset is
    harmless.
    """

    async def attach(self, role: str) -> None:
        """Deny every action to ``role``.

        Raises:
            UpstreamError: IAM refused or failed the change.
        """
        ...

    async def detach(self, role: str) -> None:
        """Lift the deny from ``role``; a role without it is not an error.

        Raises:
            UpstreamError: IAM refused or failed the change.
        """
        ...

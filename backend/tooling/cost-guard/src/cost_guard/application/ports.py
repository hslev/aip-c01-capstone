"""Ports: what the kill switch needs from IAM and Macie, and the errors they raise."""

from dataclasses import dataclass
from typing import Literal, Protocol, override

# Why a role can't take or lose the deny; a retry won't change it.
#   policy-quota-full: the role already holds its managed-policy quota.
#   legacy-inline-deny: the role still carries the pre-#63 inline deny, which
#     cost-guard may no longer delete; the owner removes it by hand.
type BlockReason = Literal["policy-quota-full", "legacy-inline-deny"]


@dataclass(kw_only=True)
class UpstreamError(Exception):
    """IAM or Macie failed to answer or to apply a change.

    Carries IDs only (operation and role name, if any), never response text.
    """

    dependency: str
    operation: str
    role: str | None = None

    @override
    def __str__(self) -> str:
        """Name the failing call and role."""
        target = f" for role {self.role}" if self.role is not None else ""
        return f"{self.dependency} {self.operation} failed{target}"


@dataclass(kw_only=True)
class DenyBlockedError(Exception):
    """The deny can't be changed on ``role`` until a person acts."""

    role: str
    reason: BlockReason

    @override
    def __str__(self) -> str:
        """Name the role and the reason."""
        return f"deny blocked for role {self.role}: {self.reason}"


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
            DenyBlockedError: the role is at its managed-policy quota.
        """
        ...

    async def detach(self, role: str) -> None:
        """Lift the deny from ``role``; a role without it is not an error.

        Raises:
            UpstreamError: IAM refused or failed the change.
            DenyBlockedError: the role still carries the legacy inline deny.
        """
        ...


class SensitiveDataDiscovery(Protocol):
    """Macie, which bills by the day and doesn't run under a role we can deny.

    Both calls are idempotent. An account without Macie has nothing to pause, so
    there neither is an error.
    """

    async def pause(self) -> None:
        """Suspend Macie: billing stops, settings and findings stay.

        Raises:
            UpstreamError: Macie refused or failed the change.
        """
        ...

    async def resume(self) -> None:
        """Turn a suspended Macie back on.

        Raises:
            UpstreamError: Macie refused or failed the change.
        """
        ...

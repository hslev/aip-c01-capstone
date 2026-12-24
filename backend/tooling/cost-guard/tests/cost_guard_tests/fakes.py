"""In-memory fakes of what cost-guard changes: the account's roles, and Macie."""

from dataclasses import dataclass, field
from typing import Literal

from cost_guard.application import DenyBlockedError, UpstreamError


@dataclass(kw_only=True)
class InMemoryIam:
    """Project roles plus which of them carry the deny policy.

    ``failing`` names roles whose attach/detach fails like an IAM outage would;
    ``quota_full`` roles already hold their managed-policy quota;
    ``legacy_denied`` roles carry the pre-#63 inline deny.
    """

    project_roles: list[str]
    denied: set[str] = field(default_factory=set)
    failing: set[str] = field(default_factory=set)
    quota_full: set[str] = field(default_factory=set)
    legacy_denied: set[str] = field(default_factory=set)

    async def list_project_roles(self) -> list[str]:
        """Every role tagged with the project tag."""
        return list(self.project_roles)

    async def attach(self, role: str) -> None:
        """Deny everything to ``role``; repeating it is harmless."""
        self._fail_if_failing(role, "AttachRolePolicy")
        if role in self.quota_full and role not in self.denied:
            raise DenyBlockedError(role=role, reason="policy-quota-full")
        self.denied.add(role)

    async def detach(self, role: str) -> None:
        """Lift the deny from ``role``; a role without it is fine."""
        self._fail_if_failing(role, "DetachRolePolicy")
        self.denied.discard(role)
        if role in self.legacy_denied:
            raise DenyBlockedError(role=role, reason="legacy-inline-deny")

    def _fail_if_failing(self, role: str, operation: str) -> None:
        if role in self.failing:
            raise UpstreamError(dependency="iam", operation=operation, role=role)


@dataclass(kw_only=True)
class InMemoryMacie:
    """The account's Macie session.

    ``status`` is ``NOT_ENABLED`` in an account that never turned Macie on.
    ``failing`` makes every change fail like an outage would.
    """

    status: Literal["ENABLED", "PAUSED", "NOT_ENABLED"] = "ENABLED"
    failing: bool = False

    async def pause(self) -> None:
        """Suspend Macie; repeating it, or having no Macie, is harmless."""
        self._change_to("PAUSED")

    async def resume(self) -> None:
        """Turn a suspended Macie back on; harmless like ``pause``."""
        self._change_to("ENABLED")

    def _change_to(self, status: Literal["ENABLED", "PAUSED"]) -> None:
        if self.failing:
            raise UpstreamError(dependency="macie", operation="UpdateMacieSession")
        if self.status != "NOT_ENABLED":
            self.status = status

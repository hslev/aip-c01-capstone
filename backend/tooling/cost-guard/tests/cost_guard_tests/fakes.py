"""In-memory fake of the account's IAM roles, implementing both cost-guard ports."""

from dataclasses import dataclass, field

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

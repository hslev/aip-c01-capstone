"""In-memory fake of the account's IAM roles, implementing both cost-guard ports."""

from dataclasses import dataclass, field

from cost_guard.application import UpstreamError


@dataclass(kw_only=True)
class InMemoryIam:
    """Project roles plus which of them carry the deny policy.

    ``failing`` names roles whose attach/detach fails like an IAM outage would.
    """

    project_roles: list[str]
    denied: set[str] = field(default_factory=set)
    failing: set[str] = field(default_factory=set)

    async def list_project_roles(self) -> list[str]:
        """Every role tagged with the project tag."""
        return list(self.project_roles)

    async def attach(self, role: str) -> None:
        """Deny everything to ``role``; repeating it is harmless."""
        self._fail_if_failing(role, "PutRolePolicy")
        self.denied.add(role)

    async def detach(self, role: str) -> None:
        """Lift the deny from ``role``; a role without it is fine."""
        self._fail_if_failing(role, "DeleteRolePolicy")
        self.denied.discard(role)

    def _fail_if_failing(self, role: str, operation: str) -> None:
        if role in self.failing:
            raise UpstreamError(dependency="iam", operation=operation, role=role)

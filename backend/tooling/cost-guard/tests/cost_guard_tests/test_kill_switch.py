"""The kill switch denies project roles at the budget cap and lifts it on reset."""

from cost_guard.application import (
    EngageCommand,
    EngageKillSwitch,
    ResetCommand,
    ResetKillSwitch,
)

from .fakes import InMemoryIam


async def test_engage_denies_every_project_role() -> None:
    """At the budget cap nothing tagged with the project may keep spending."""
    iam = InMemoryIam(project_roles=["claims-intake", "portfolio-query"])
    engage = EngageKillSwitch(roles=iam, deny=iam)

    result = await engage(EngageCommand(excluded_roles=frozenset()))

    assert iam.denied == {"claims-intake", "portfolio-query"}
    assert result.changed == ("claims-intake", "portfolio-query")
    assert result.failed == ()


async def test_engage_spares_excluded_roles() -> None:
    """Deploy roles and the guard's own role keep working, so a reset stays possible."""
    iam = InMemoryIam(project_roles=["claims-intake", "gha-apply", "cost-guard"])
    engage = EngageKillSwitch(roles=iam, deny=iam)

    result = await engage(
        EngageCommand(excluded_roles=frozenset({"gha-apply", "cost-guard"}))
    )

    assert iam.denied == {"claims-intake"}
    assert result.changed == ("claims-intake",)


async def test_engage_keeps_going_when_one_role_fails() -> None:
    """One IAM failure never leaves the other roles running; it is reported."""
    iam = InMemoryIam(
        project_roles=["claims-intake", "portfolio-query"], failing={"claims-intake"}
    )
    engage = EngageKillSwitch(roles=iam, deny=iam)

    result = await engage(EngageCommand(excluded_roles=frozenset()))

    assert iam.denied == {"portfolio-query"}
    assert result.failed == ("claims-intake",)


async def test_reset_lifts_the_deny_from_every_project_role() -> None:
    """Reset restores every project role, excluded or not, and is safe to repeat."""
    iam = InMemoryIam(
        project_roles=["claims-intake", "portfolio-query", "gha-apply"],
        denied={"claims-intake", "portfolio-query"},
    )
    reset = ResetKillSwitch(roles=iam, deny=iam)

    result = await reset(ResetCommand())

    assert iam.denied == set()
    assert result.changed == ("claims-intake", "gha-apply", "portfolio-query")

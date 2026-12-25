"""The kill switch denies roles and pauses Macie at the cap; reset undoes both."""

from typing import override

from cost_guard.application import (
    BlockedRole,
    EngageCommand,
    EngageKillSwitch,
    ResetCommand,
    ResetKillSwitch,
)

from .fakes import InMemoryIam, InMemoryMacie

_ENGAGE = EngageCommand(excluded_roles=frozenset())


async def test_engage_denies_every_project_role() -> None:
    """At the budget cap nothing tagged with the project may keep spending."""
    iam = InMemoryIam(project_roles=["claims-intake", "portfolio-query"])
    engage = EngageKillSwitch(roles=iam, deny=iam, discovery=InMemoryMacie())

    result = await engage(EngageCommand(excluded_roles=frozenset()))

    assert iam.denied == {"claims-intake", "portfolio-query"}
    assert result.changed == ("claims-intake", "portfolio-query")
    assert result.failed == ()


async def test_engage_spares_excluded_roles() -> None:
    """Deploy roles and the guard's own role keep working, so a reset stays possible."""
    iam = InMemoryIam(project_roles=["claims-intake", "gha-apply", "cost-guard"])
    engage = EngageKillSwitch(roles=iam, deny=iam, discovery=InMemoryMacie())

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
    engage = EngageKillSwitch(roles=iam, deny=iam, discovery=InMemoryMacie())

    result = await engage(EngageCommand(excluded_roles=frozenset()))

    assert iam.denied == {"portfolio-query"}
    assert result.failed == ("claims-intake",)


async def test_reset_lifts_the_deny_from_every_project_role() -> None:
    """Reset restores every project role, excluded or not, and is safe to repeat."""
    iam = InMemoryIam(
        project_roles=["claims-intake", "portfolio-query", "gha-apply"],
        denied={"claims-intake", "portfolio-query"},
    )
    reset = ResetKillSwitch(roles=iam, deny=iam, discovery=InMemoryMacie())

    result = await reset(ResetCommand())

    assert iam.denied == set()
    assert result.changed == ("claims-intake", "gha-apply", "portfolio-query")


async def test_engage_reports_a_role_at_its_managed_policy_quota_as_blocked() -> None:
    """A full role can't take the deny; a retry won't help, so it is named apart."""
    iam = InMemoryIam(
        project_roles=["claims-intake", "portfolio-query"],
        quota_full={"claims-intake"},
    )
    engage = EngageKillSwitch(roles=iam, deny=iam, discovery=InMemoryMacie())

    result = await engage(EngageCommand(excluded_roles=frozenset()))

    assert iam.denied == {"portfolio-query"}
    assert result.changed == ("portfolio-query",)
    assert result.failed == ()
    assert result.blocked == (
        BlockedRole(role="claims-intake", reason="policy-quota-full"),
    )


async def test_reset_reports_a_role_with_the_legacy_inline_deny_as_blocked() -> None:
    """A role denied before #63 is still denied; claiming it released would lie."""
    iam = InMemoryIam(
        project_roles=["claims-intake", "portfolio-query"],
        denied={"portfolio-query"},
        legacy_denied={"claims-intake"},
    )
    reset = ResetKillSwitch(roles=iam, deny=iam, discovery=InMemoryMacie())

    result = await reset(ResetCommand())

    assert iam.denied == set()
    assert result.changed == ("portfolio-query",)
    assert result.blocked == (
        BlockedRole(role="claims-intake", reason="legacy-inline-deny"),
    )


async def test_engage_pauses_macie_only_after_every_role_is_denied() -> None:
    """The roles spend far more than Macie does, so Macie never keeps them waiting."""
    iam = InMemoryIam(project_roles=["claims-intake", "portfolio-query"])
    denied_before_the_pause: set[str] = set()

    class RecordingMacie(InMemoryMacie):
        @override
        async def pause(self) -> None:
            denied_before_the_pause.update(iam.denied)
            await super().pause()

    macie = RecordingMacie()

    result = await EngageKillSwitch(roles=iam, deny=iam, discovery=macie)(_ENGAGE)

    assert denied_before_the_pause == {"claims-intake", "portfolio-query"}
    assert macie.status == "PAUSED"
    assert result.complete


async def test_a_failed_pause_leaves_the_roles_denied_and_the_run_incomplete() -> None:
    """The denies are what caps the spending; the pause is tried again by a rerun."""
    iam = InMemoryIam(project_roles=["claims-intake", "portfolio-query"])
    macie = InMemoryMacie(failing=True)
    engage = EngageKillSwitch(roles=iam, deny=iam, discovery=macie)

    first = await engage(_ENGAGE)
    denied_after_the_first = set(iam.denied)
    macie.failing = False
    second = await engage(_ENGAGE)

    assert denied_after_the_first == {"claims-intake", "portfolio-query"}
    assert first.changed == ("claims-intake", "portfolio-query")
    assert first.discovery_failed
    assert not first.complete
    assert second.complete
    assert macie.status == "PAUSED"


async def test_a_role_that_fails_does_not_keep_macie_running() -> None:
    """Whatever can be stopped at the cap is stopped, in one run."""
    iam = InMemoryIam(project_roles=["claims-intake"], failing={"claims-intake"})
    macie = InMemoryMacie()

    result = await EngageKillSwitch(roles=iam, deny=iam, discovery=macie)(_ENGAGE)

    assert macie.status == "PAUSED"
    assert not result.discovery_failed
    assert not result.complete


async def test_reset_turns_macie_back_on() -> None:
    """One reset ends the whole emergency; nobody has to remember Macie."""
    iam = InMemoryIam(project_roles=["claims-intake"], denied={"claims-intake"})
    macie = InMemoryMacie(status="PAUSED")

    result = await ResetKillSwitch(roles=iam, deny=iam, discovery=macie)(ResetCommand())

    assert macie.status == "ENABLED"
    assert result.complete


async def test_a_failed_resume_still_releases_the_roles_and_is_reported() -> None:
    """The app comes back even if Macie doesn't, and the operator hears of it."""
    iam = InMemoryIam(project_roles=["claims-intake"], denied={"claims-intake"})
    macie = InMemoryMacie(status="PAUSED", failing=True)

    result = await ResetKillSwitch(roles=iam, deny=iam, discovery=macie)(ResetCommand())

    assert iam.denied == set()
    assert result.discovery_failed
    assert not result.complete

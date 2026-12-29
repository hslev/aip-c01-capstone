"""Which changes need a deploy: the plan and apply workflows ask this."""

import pytest

from repo_checks.deploy_paths import main, touches_deploy


@pytest.mark.parametrize(
    "changed",
    [
        ["infra/stacks/bootstrap/cost_guard.tf"],
        ["infra/policies/iam-reference.json"],
        ["backend/tooling/cost-guard/src/cost_guard/adapters/iam.py"],
        # cost-guard's zip bundles capstone-platform.
        ["backend/shared/platform/src/capstone_platform/__init__.py"],
        # The zip build and the IAM gate's ignore list run from repo-checks.
        ["backend/tooling/repo-checks/src/repo_checks/deployable_zip.py"],
        # Run after claims-handling is applied.
        ["backend/tooling/macie-checks/src/macie_checks/discovery.py"],
        # Zipped into the dev-tools stack's Lambda.
        ["backend/tooling/persona-tokens/src/persona_tokens/application/issue.py"],
        # The dev-tools stack gives the Lambda its list of Personas from this file.
        ["frontend/web/src/shared/persona/personas.json"],
        ["uv.lock"],
        # The stack's `Version` default tag reads it (#75).
        ["VERSION"],
        ["mise.ci.toml"],
        ["audit-ignores.toml"],
        [".github/workflows/plan.yml"],
        # Pins the commits of the actions the plan runs.
        [".github/workflows/actions.lock"],
        # Zipped into the Lambdas, with the shared packages it imports.
        ["backend/claims-handling/core/src/claims_handling/domain/claim.py"],
        ["backend/shared/contracts/openapi/api.json"],
        # Published after the last stack.
        ["frontend/web/src/main.ts"],
        ["frontend/api-client/src/index.ts"],
        ["bun.lock"],
        ["package.json"],
        ["docs/adr/0001-deployables.md", "infra/mise.toml"],
    ],
)
def test_a_change_to_what_the_plan_builds_or_runs_needs_it(changed: list[str]) -> None:
    """Any one such file is enough."""
    assert touches_deploy(changed)


@pytest.mark.parametrize(
    "changed",
    [
        # Its stack has no code of ours, and CI never loads its data.
        ["backend/portfolio-analytics/admin/mise.toml"],
        # A package's own mise.toml, not the root one.
        ["backend/tooling/evals/mise.toml"],
        ["docs/adr/0001-deployables.md"],
        [".github/workflows/ci.yml"],
        # Same prefix, different folder.
        ["infrastructure-notes.md"],
        [],
    ],
)
def test_other_changes_skip_it(changed: list[str]) -> None:
    """A skipped plan job still reports, so it never blocks such a PR."""
    assert not touches_deploy(changed)


def test_an_unknown_base_commit_plans(capsys: pytest.CaptureFixture[str]) -> None:
    """GitHub's all-zero `before` on a first push: plan when unsure."""
    main(["0" * 40, "HEAD"])

    assert capsys.readouterr().out == "true\n"


def test_an_empty_diff_skips_the_plan(capsys: pytest.CaptureFixture[str]) -> None:
    """The CLI answers from the real git diff."""
    main(["HEAD", "HEAD"])

    assert capsys.readouterr().out == "false\n"

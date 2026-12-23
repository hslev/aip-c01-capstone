"""Workflows never hold AWS keys, and only environment-gated jobs reach AWS (#29, #54).

PR CI runs untrusted branch code, so it must not be able to touch the account;
the OIDC roles trust only `environment:` subjects, and this guard keeps every
other job from even asking for a token.
"""

from typing import TYPE_CHECKING

import pytest

from repo_checks.repo import repo_root
from repo_checks.workflow_guard import workflow_violations

if TYPE_CHECKING:
    from pathlib import Path


def _workflow(root: Path, text: str, name: str = "wf.yml") -> None:
    path = root / ".github" / "workflows" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_the_repo_workflows_hold_no_aws_credentials() -> None:
    """The committed workflows pass the guard."""
    assert workflow_violations(repo_root()) == []


def test_a_static_access_key_secret_is_a_violation(tmp_path: Path) -> None:
    """Long-lived keys are banned outright: CI gets AWS only through OIDC."""
    _workflow(
        tmp_path,
        """
jobs:
  deploy:
    runs-on: ubuntu-latest
    env:
      AWS_SECRET_ACCESS_KEY: ${{ secrets.KEY }}
    steps: [{run: "true"}]
""",
    )

    assert workflow_violations(tmp_path) == [
        ".github/workflows/wf.yml: workflow-static-aws-keys: AWS_SECRET_ACCESS_KEY"
    ]


def test_an_oidc_token_outside_a_dev_environment_is_a_violation(
    tmp_path: Path,
) -> None:
    """A job without a `dev-*` environment can't be trusted with an AWS role."""
    _workflow(
        tmp_path,
        """
permissions:
  id-token: write
jobs:
  check:
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
""",
    )

    assert workflow_violations(tmp_path) == [
        ".github/workflows/wf.yml: workflow-aws-outside-environment: job `check`"
    ]


def test_configure_aws_credentials_outside_a_dev_environment_is_a_violation(
    tmp_path: Path,
) -> None:
    """Assuming a role is AWS access even when the token comes from elsewhere."""
    _workflow(
        tmp_path,
        """
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: aws-actions/configure-aws-credentials@v5
""",
    )

    assert workflow_violations(tmp_path) == [
        ".github/workflows/wf.yml: workflow-aws-outside-environment: job `check`"
    ]


def test_write_all_permissions_grant_an_oidc_token(tmp_path: Path) -> None:
    """`write-all` includes `id-token: write`, so it counts as AWS access."""
    _workflow(
        tmp_path,
        """
jobs:
  check:
    runs-on: ubuntu-latest
    permissions: write-all
    steps: [{run: "true"}]
""",
    )

    assert workflow_violations(tmp_path) == [
        ".github/workflows/wf.yml: workflow-aws-outside-environment: job `check`"
    ]


def test_an_oidc_job_in_a_dev_environment_passes(tmp_path: Path) -> None:
    """The plan/apply/test-runner jobs (#61) are how CI is meant to reach AWS."""
    _workflow(
        tmp_path,
        """
on:
  push:
    branches: [main]
    paths: ["infra/**"]
permissions: {}
jobs:
  plan:
    runs-on: ubuntu-latest
    environment: dev-plan
    permissions:
      id-token: write
    steps:
      - uses: aws-actions/configure-aws-credentials@v5
  apply:
    runs-on: ubuntu-latest
    environment:
      name: dev-apply
    permissions:
      id-token: write
    steps: [{run: "true"}]
""",
    )

    assert workflow_violations(tmp_path) == []


def test_a_job_level_permission_overrides_the_workflow_default(
    tmp_path: Path,
) -> None:
    """GitHub applies job permissions instead of, not on top of, workflow ones."""
    _workflow(
        tmp_path,
        """
permissions:
  id-token: write
jobs:
  check:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps: [{run: "true"}]
""",
    )

    assert workflow_violations(tmp_path) == []


def test_an_apply_job_in_a_pull_request_workflow_is_a_violation(
    tmp_path: Path,
) -> None:
    """Only reviewed code deploys: dev-apply runs from pushes to main alone (#61)."""
    _workflow(
        tmp_path,
        """
on: pull_request
jobs:
  apply:
    runs-on: ubuntu-latest
    environment: dev-apply
    permissions:
      id-token: write
    steps: [{run: "true"}]
""",
    )

    assert workflow_violations(tmp_path) == [
        ".github/workflows/wf.yml: workflow-apply-off-main: job `apply`"
    ]


def test_an_apply_job_on_pushes_to_any_branch_is_a_violation(
    tmp_path: Path,
) -> None:
    """A push trigger without `branches: [main]` deploys every pushed branch."""
    _workflow(
        tmp_path,
        """
on: [push]
jobs:
  apply:
    runs-on: ubuntu-latest
    environment:
      name: dev-apply
    steps: [{run: "true"}]
""",
    )

    assert workflow_violations(tmp_path) == [
        ".github/workflows/wf.yml: workflow-apply-off-main: job `apply`"
    ]


def test_an_apply_job_with_a_manual_trigger_is_a_violation(tmp_path: Path) -> None:
    """`workflow_dispatch` runs on any branch the caller picks, so it can't deploy."""
    _workflow(
        tmp_path,
        """
on:
  push:
    branches: [main]
  workflow_dispatch:
jobs:
  apply:
    runs-on: ubuntu-latest
    environment: dev-apply
    steps: [{run: "true"}]
""",
    )

    assert workflow_violations(tmp_path) == [
        ".github/workflows/wf.yml: workflow-apply-off-main: job `apply`"
    ]


def test_an_environment_chosen_by_expression_is_not_trusted_with_aws(
    tmp_path: Path,
) -> None:
    """An expression could pick dev-apply at run time, so it never counts."""
    _workflow(
        tmp_path,
        """
on: pull_request
jobs:
  apply:
    runs-on: ubuntu-latest
    environment: ${{ 'dev-apply' }}
    permissions:
      id-token: write
    steps: [{run: "true"}]
""",
    )

    assert workflow_violations(tmp_path) == [
        ".github/workflows/wf.yml: workflow-aws-outside-environment: job `apply`"
    ]


def _action(root: Path, name: str, text: str) -> None:
    path = root / ".github" / "actions" / name / "action.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


# `$/` runs the action at the workflow's own commit, and actions.lock pins
# what it uses; `./` runs whatever the workspace holds.
@pytest.mark.parametrize("prefix", ["./", "$/"])
def test_a_role_assumed_inside_a_local_action_counts_for_the_job(
    tmp_path: Path, prefix: str
) -> None:
    """Moving the role step into a composite action must not hide it."""
    _action(
        tmp_path,
        "plan",
        """
runs:
  using: composite
  steps:
    - uses: aws-actions/configure-aws-credentials@v6.3.2
      with: {role-to-assume: arn}
""",
    )
    _workflow(
        tmp_path,
        """
jobs:
  plan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7.0.1
      - uses: PREFIX.github/actions/plan
""".replace("PREFIX", prefix),
    )

    assert workflow_violations(tmp_path) == [
        ".github/workflows/wf.yml: workflow-aws-outside-environment: job `plan`"
    ]


def test_a_static_access_key_in_a_local_action_is_a_violation(tmp_path: Path) -> None:
    """Actions are scanned for long-lived key names like workflows are."""
    _action(
        tmp_path,
        "plan",
        """
runs:
  using: composite
  steps:
    - run: "true"
      shell: bash
      env: {AWS_ACCESS_KEY_ID: "${{ inputs.key }}"}
""",
    )

    assert workflow_violations(tmp_path) == [
        ".github/actions/plan/action.yml: workflow-static-aws-keys: AWS_ACCESS_KEY_ID"
    ]


def test_a_local_action_that_calls_itself_is_followed_once(tmp_path: Path) -> None:
    """A cycle is GitHub's error to report; the guard still answers."""
    _action(
        tmp_path,
        "loop",
        """
runs:
  using: composite
  steps:
    - uses: $/.github/actions/loop
""",
    )
    _workflow(
        tmp_path,
        """
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: $/.github/actions/loop
""",
    )

    assert workflow_violations(tmp_path) == []


@pytest.mark.parametrize(
    "step",
    [
        "{uses: actions/checkout@v7, with: {lfs: true}}",
        "{run: git lfs pull}",
        "{run: git lfs fetch --all}",
        "{run: mise run nfip:load}",
        "{run: mise run //backend/portfolio-analytics/admin:nfip:fetch}",
    ],
)
def test_a_workflow_that_downloads_or_loads_nfip_data_is_a_violation(
    tmp_path: Path, step: str
) -> None:
    """CI never needs the 108 MB file: LFS bandwidth is metered, loads are manual."""
    _workflow(
        tmp_path,
        f"""
jobs:
  check:
    runs-on: ubuntu-latest
    steps: [{step}]
""",
    )

    violations = workflow_violations(tmp_path)

    assert len(violations) == 1
    assert "workflow-nfip-data" in violations[0]


@pytest.mark.parametrize(
    "step",
    [
        "{uses: actions/checkout@v7, with: {lfs: false}}",
        "{run: git lfs pull --include=golden/smoke}",
    ],
)
def test_a_workflow_may_pull_other_lfs_files_by_path(tmp_path: Path, step: str) -> None:
    """Evals will need the golden set's PDFs; only a pull of everything is banned."""
    _workflow(
        tmp_path,
        f"""
jobs:
  check:
    runs-on: ubuntu-latest
    steps: [{step}]
""",
    )

    assert workflow_violations(tmp_path) == []

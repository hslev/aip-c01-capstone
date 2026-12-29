"""`infra/scripts/deploy.sh` takes every stack through CI in order (#111).

The real script runs with stand-ins for `mise`, `aws` and `tofu` first on the PATH:
they write down each call, and fail where a test tells them to.
"""

import json
import os
import subprocess
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from pathlib import Path

# Each run starts a few dozen short processes: past the 1 s unit budget.
pytestmark = pytest.mark.timeout(60)

STACKS = [
    "bootstrap",
    "foundation",
    "claims-handling",
    "portfolio-analytics",
    "dev-tools",
    "web",
]
SITE = "https://d111.cloudfront.net"

_MISE = """\
#!/usr/bin/env bash
echo "$*" >> "$STUB_DIR/calls"
if [[ "$*" == "run //infra:plan "* ]]; then
  echo "Plan: 1 to add, 0 to change, 0 to destroy."
fi
if [[ "$*" == "run //infra:web:publish" ]]; then echo "$STUB_SITE"; fi
if [[ "$*" == "$STUB_FAILS" ]]; then echo "$STUB_ERROR" >&2; exit 1; fi
"""
# Answers like the real CLI: a missing parameter is not an error.
_AWS = """\
#!/usr/bin/env bash
if [[ -n "$STUB_AWS_ERROR" ]]; then echo "$STUB_AWS_ERROR" >&2; exit 254; fi
missing=()
for argument in "$@"; do
  if [[ "$argument" == /* && " $STUB_MISSING " == *" $argument "* ]]; then
    missing+=("$argument")
  fi
done
jq -n '{Parameters: [], InvalidParameters: $ARGS.positional}' --args "${missing[@]}"
"""
_TOFU = """\
#!/usr/bin/env bash
echo "$STUB_CALLBACKS"
"""


@dataclass(frozen=True, slots=True, kw_only=True)
class Run:
    """What one run of the script did."""

    exit_code: int
    output: str
    calls: list[str]
    summary: str


@dataclass(slots=True, kw_only=True)
class Pipeline:
    """Runs the script against an account in a given condition."""

    stubs: Path
    missing: list[str] = field(default_factory=list)
    fails: str = ""
    error: str = "Error: it broke"
    aws_error: str = ""
    callbacks: list[str] = field(default_factory=lambda: [f"{SITE}/"])

    def run(self, mode: str) -> Run:
        """Run `deploy.sh <mode>` as the workflow does."""
        summary = self.stubs / "summary.md"
        result = subprocess.run(  # noqa: S603 -- fixed argv, no shell (expires 2027-12-31)
            [repo_root() / "infra/scripts/deploy.sh", mode],
            env={
                **os.environ,
                "PATH": f"{self.stubs}:{os.environ['PATH']}",
                "TF_VAR_environment": "dev",
                "GITHUB_STEP_SUMMARY": str(summary),
                "STUB_DIR": str(self.stubs),
                "STUB_SITE": SITE,
                "STUB_FAILS": self.fails,
                "STUB_ERROR": self.error,
                "STUB_MISSING": " ".join(self.missing),
                "STUB_AWS_ERROR": self.aws_error,
                "STUB_CALLBACKS": json.dumps(self.callbacks),
            },
            capture_output=True,
            text=True,
            check=False,
        )
        calls = self.stubs / "calls"
        return Run(
            exit_code=result.returncode,
            output=result.stdout + result.stderr,
            calls=calls.read_text().splitlines() if calls.exists() else [],
            summary=summary.read_text() if summary.exists() else "",
        )


@pytest.fixture
def pipeline(tmp_path: Path) -> Pipeline:
    """An account in which every stack is already deployed."""
    for name, body in {"mise": _MISE, "aws": _AWS, "tofu": _TOFU}.items():
        stub = tmp_path / name
        stub.write_text(body)
        stub.chmod(0o755)
    return Pipeline(stubs=tmp_path)


def _planned(run: Run) -> list[str]:
    prefix = "run //infra:plan "
    return [call.removeprefix(prefix) for call in run.calls if call.startswith(prefix)]


def _applied(run: Run) -> list[str]:
    prefix = "run //infra:apply "
    return [call.removeprefix(prefix) for call in run.calls if call.startswith(prefix)]


def test_a_deploy_applies_every_stack_in_order_and_then_publishes(
    pipeline: Pipeline,
) -> None:
    """A stack reads only the stacks before it, and each plan passes the IAM gate."""
    run = pipeline.run("deploy")

    assert run.exit_code == 0, run.output
    steps = [
        call
        for stack in STACKS
        for call in (
            f"run //infra:plan {stack}",
            f"run //infra:validate-iam stacks/{stack}/plan.json",
            f"run //infra:apply {stack}",
        )
    ]
    # Macie reads every bucket until this leaves out all but the intake bucket.
    configured = steps.index("run //infra:apply claims-handling") + 1
    steps.insert(configured, "run //infra:macie:configure")
    assert run.calls == [
        "run //frontend/web:build",
        *steps,
        "run //infra:web:publish",
    ]


def test_a_pull_request_plans_every_stack_and_changes_nothing(
    pipeline: Pipeline,
) -> None:
    """Every plan passes the IAM gate; only the counts reach the public summary."""
    run = pipeline.run("plan")

    assert run.exit_code == 0, run.output
    assert _planned(run) == STACKS
    assert f"run //infra:validate-iam stacks/{STACKS[-1]}/plan.json" in run.calls
    assert not _applied(run)
    assert "run //infra:web:publish" not in run.calls
    assert "run //infra:macie:configure" not in run.calls
    assert run.summary.count("Plan: 1 to add, 0 to change, 0 to destroy.") == len(
        STACKS
    )


@pytest.mark.parametrize(
    "fails",
    [
        "run //infra:plan claims-handling",
        "run //infra:validate-iam stacks/claims-handling/plan.json",
        # What a failed migration does: it runs inside this apply.
        "run //infra:apply claims-handling",
    ],
)
def test_a_failure_stops_the_deploy(pipeline: Pipeline, fails: str) -> None:
    """Nothing after it is applied, and the site keeps its old files."""
    pipeline.fails = fails

    run = pipeline.run("deploy")

    assert run.exit_code != 0
    assert run.calls[-1] == fails
    assert "claims-handling" in run.output.splitlines()[-1]


def test_a_pull_request_skips_a_stack_whose_inputs_are_not_deployed(
    pipeline: Pipeline,
) -> None:
    """A plan can't read what a stack before it hasn't published yet."""
    pipeline.missing = ["/aip-c01-capstone/dev/claims-handling/upload-origin"]

    run = pipeline.run("plan")

    assert run.exit_code == 0, run.output
    assert _planned(run) == STACKS[:-1]
    assert "/aip-c01-capstone/dev/claims-handling/upload-origin" in run.output
    assert "web: not planned" in run.summary


def test_a_deploy_does_not_skip_a_stack(pipeline: Pipeline) -> None:
    """The stacks before it were just applied, so a missing value is a fault."""
    pipeline.missing = ["/aip-c01-capstone/dev/foundation/issuer"]

    run = pipeline.run("deploy")

    assert run.exit_code != 0
    assert _applied(run) == ["bootstrap", "foundation"]
    assert "/aip-c01-capstone/dev/foundation/issuer" in run.output


@pytest.mark.parametrize("mode", ["plan", "deploy"])
def test_missing_rights_name_the_way_out(pipeline: Pipeline, mode: str) -> None:
    """CI can't give itself rights, so the message says who can, and how."""
    pipeline.aws_error = (
        "An error occurred (AccessDeniedException) when calling the GetParameters "
        "operation: User is not authorized to perform: ssm:GetParameters"
    )

    run = pipeline.run(mode)

    assert run.exit_code != 0
    assert "claims-handling" not in _planned(run)
    assert "apply bootstrap by hand" in run.output


def test_a_denied_plan_names_the_way_out_too(pipeline: Pipeline) -> None:
    """The first stack a new right is missing for fails in OpenTofu, not here."""
    pipeline.fails = "run //infra:plan foundation"
    pipeline.error = "Error: reading Cognito User Pool: AccessDeniedException"

    run = pipeline.run("plan")

    assert run.exit_code != 0
    assert "apply bootstrap by hand" in run.output


def test_a_site_that_sign_in_does_not_know_is_reported(pipeline: Pipeline) -> None:
    """The first deploy ends here: the site's address is known only now."""
    pipeline.callbacks = ["http://localhost:5173/"]

    run = pipeline.run("deploy")

    assert run.exit_code == 0, run.output
    warning = next(line for line in run.output.splitlines() if "::warning" in line)
    assert f'"{SITE}"' in warning
    assert "infra/stacks/foundation/envs/dev.tfvars" in warning


def test_a_known_site_is_not_reported(pipeline: Pipeline) -> None:
    """The everyday deploy stays quiet."""
    assert "::warning" not in pipeline.run("deploy").output

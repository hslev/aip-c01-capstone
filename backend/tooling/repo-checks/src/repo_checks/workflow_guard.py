"""Workflow AWS-credential guard: PR CI can never reach the account (#29, #54).

Two rules over ``.github/workflows/*.y(a)ml``:

- ``workflow-static-aws-keys``: no long-lived key names anywhere in a
  workflow. CI gets AWS only through OIDC.
- ``workflow-aws-outside-environment``: a job that can mint an OIDC token
  (``id-token: write``, or ``write-all``) or assumes a role with
  ``aws-actions/configure-aws-credentials`` must run in a ``dev-*`` GitHub
  environment. The CI roles trust only ``environment:`` subjects (#54), so any
  other job asking for AWS is a mistake, and on a PR it would hand the account
  to untrusted branch code.

Each violation is one line ``<path>: <rule id>: <detail>``.
"""

import re
from typing import TYPE_CHECKING, Any

import yaml

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

_STATIC_KEYS = re.compile(
    r"AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY|AWS_SESSION_TOKEN"
    r"|aws-access-key-id|aws-secret-access-key|aws-session-token"
)
_ASSUME_ROLE_ACTION = "aws-actions/configure-aws-credentials@"
_AWS_ENVIRONMENT = re.compile(r"^dev-[a-z]+$")


def workflow_violations(root: Path) -> list[str]:
    """Every AWS-credential violation in the workflows under ``root``."""
    workflows = root / ".github" / "workflows"
    paths = sorted([*workflows.glob("*.yml"), *workflows.glob("*.yaml")])
    return [
        f"{path.relative_to(root)}: {problem}"
        for path in paths
        for problem in _problems(path.read_text())
    ]


def _problems(text: str) -> Iterator[str]:
    for key in sorted(set(_STATIC_KEYS.findall(text))):
        yield f"workflow-static-aws-keys: {key}"
    workflow = yaml.safe_load(text) or {}
    default_permissions = workflow.get("permissions")
    for name, job in (workflow.get("jobs") or {}).items():
        permissions = job.get("permissions", default_permissions)
        reaches_aws = _grants_id_token(permissions) or _assumes_role(job)
        if reaches_aws and not _in_aws_environment(job):
            yield f"workflow-aws-outside-environment: job `{name}`"


def _grants_id_token(permissions: object) -> bool:
    # Raw YAML: absent, a string such as `write-all`, or a scope mapping.
    if isinstance(permissions, dict):
        return bool(permissions.get("id-token") == "write")
    return permissions == "write-all"


def _assumes_role(job: Mapping[str, Any]) -> bool:
    return any(
        str(step.get("uses", "")).startswith(_ASSUME_ROLE_ACTION)
        for step in job.get("steps") or []
    )


def _in_aws_environment(job: Mapping[str, Any]) -> bool:
    environment = job.get("environment")
    if isinstance(environment, dict):
        environment = environment.get("name")
    return isinstance(environment, str) and bool(_AWS_ENVIRONMENT.match(environment))


__all__ = ["workflow_violations"]

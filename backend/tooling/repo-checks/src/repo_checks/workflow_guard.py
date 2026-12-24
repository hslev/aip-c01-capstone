"""Workflow AWS-credential guard: PR CI can never reach the account (#29, #54).

Four rules over ``.github/workflows/*.y(a)ml``:

- ``workflow-static-aws-keys``: no long-lived key names anywhere in a
  workflow. CI gets AWS only through OIDC.
- ``workflow-aws-outside-environment``: a job that can mint an OIDC token
  (``id-token: write``, or ``write-all``) or assumes a role with
  ``aws-actions/configure-aws-credentials`` must run in a ``dev-*`` GitHub
  environment. The CI roles trust only ``environment:`` subjects (#54), so any
  other job asking for AWS is a mistake, and on a PR it would hand the account
  to untrusted branch code.
- ``workflow-apply-off-main``: a job in the ``dev-apply`` environment sits in a
  workflow that only a push to ``main`` triggers (#61). The environment's
  deployment-branch rule is the real gate; this keeps a workflow edit from
  ever pointing the apply role at branch code if that setting is loosened.
- ``workflow-nfip-data``: nothing downloads the NFIP file or loads it (#116): no
  ``nfip:*`` task, which are a developer's to run. FEMA can ask for every copy to
  be destroyed, so none may end up in CI. Nor does anything pull all of Git LFS,
  now only the golden set's PDFs: no ``lfs: true`` checkout, no ``git lfs
  pull``/``fetch`` without ``--include``, because LFS bandwidth is metered.

Local composite actions (``uses: ./...`` or ``$/...``) count as part of the
job that uses them, and ``.github/actions/*/action.y(a)ml`` are scanned for
key names and NFIP data too.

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
_NFIP_DATA = re.compile(
    r"\blfs:[ \t]*['\"]?(?!['\"]?false\b)\S"
    r"|\bgit[ \t]+lfs[ \t]+(?:pull|fetch)\b(?!.*--include)"
    r"|\bnfip:\w+"
)
_ASSUME_ROLE_ACTION = "aws-actions/configure-aws-credentials@"
_AWS_ENVIRONMENT = re.compile(r"^dev-[a-z]+$")
_APPLY_ENVIRONMENT = "dev-apply"


def workflow_violations(root: Path) -> list[str]:
    """Every AWS-credential violation in the workflows and actions under ``root``."""
    workflows = root / ".github" / "workflows"
    actions = root / ".github" / "actions"
    workflow_paths = sorted([*workflows.glob("*.yml"), *workflows.glob("*.yaml")])
    action_paths = sorted(
        [*actions.glob("*/action.yml"), *actions.glob("*/action.yaml")]
    )
    return [
        f"{path.relative_to(root)}: {problem}"
        for path in workflow_paths
        for problem in _problems(root, path.read_text())
    ] + [
        f"{path.relative_to(root)}: {problem}"
        for path in action_paths
        for problem in _text_problems(path.read_text())
    ]


def _text_problems(text: str) -> Iterator[str]:
    yield from _static_keys(text)
    for found in sorted({match[0] for match in _NFIP_DATA.finditer(text)}):
        yield f"workflow-nfip-data: `{found}`"


def _static_keys(text: str) -> Iterator[str]:
    for key in sorted(set(_STATIC_KEYS.findall(text))):
        yield f"workflow-static-aws-keys: {key}"


def _problems(root: Path, text: str) -> Iterator[str]:
    yield from _text_problems(text)
    workflow = yaml.safe_load(text) or {}
    default_permissions = workflow.get("permissions")
    only_main_pushes = _only_main_pushes(workflow)
    for name, job in (workflow.get("jobs") or {}).items():
        permissions = job.get("permissions", default_permissions)
        reaches_aws = _grants_id_token(permissions) or _assumes_role(
            root, job.get("steps")
        )
        if reaches_aws and not _in_aws_environment(job):
            yield f"workflow-aws-outside-environment: job `{name}`"
        if _environment(job) == _APPLY_ENVIRONMENT and not only_main_pushes:
            yield f"workflow-apply-off-main: job `{name}`"


def _only_main_pushes(workflow: Mapping[Any, Any]) -> bool:
    # PyYAML reads the bare key `on` as the boolean True (YAML 1.1).
    triggers = workflow.get("on", workflow.get(True))
    if not isinstance(triggers, dict) or set(triggers) != {"push"}:
        return False
    push = triggers["push"]
    if not isinstance(push, dict):
        return False
    return set(push) <= {"branches", "paths", "paths-ignore"} and bool(
        push.get("branches") == ["main"]
    )


def _grants_id_token(permissions: object) -> bool:
    # Raw YAML: absent, a string such as `write-all`, or a scope mapping.
    if isinstance(permissions, dict):
        return bool(permissions.get("id-token") == "write")
    return permissions == "write-all"


def _assumes_role(
    root: Path, steps: object, followed: frozenset[str] = frozenset()
) -> bool:
    # `followed`: local actions already on this path, so a cycle ends.
    for step in steps if isinstance(steps, list) else []:
        uses = str(step.get("uses", "")) if isinstance(step, dict) else ""
        if uses.startswith(_ASSUME_ROLE_ACTION):
            return True
        local = uses.removeprefix("$/").removeprefix("./")
        if local == uses or local in followed:
            continue
        if _assumes_role(root, _local_action_steps(root, local), followed | {local}):
            return True
    return False


def _local_action_steps(root: Path, local: str) -> object:
    # A missing action file is GitHub's error to report, not this guard's.
    for name in ("action.yml", "action.yaml"):
        path = root / local / name
        if path.is_file():
            action = yaml.safe_load(path.read_text()) or {}
            return (action.get("runs") or {}).get("steps")
    return None


def _environment(job: Mapping[str, Any]) -> str | None:
    environment = job.get("environment")
    if isinstance(environment, dict):
        environment = environment.get("name")
    return environment if isinstance(environment, str) else None


def _in_aws_environment(job: Mapping[str, Any]) -> bool:
    environment = _environment(job)
    return environment is not None and bool(_AWS_ENVIRONMENT.match(environment))


__all__ = ["workflow_violations"]

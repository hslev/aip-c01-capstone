"""The vendored IAM validator config names every kind of policy we may deploy.

The gate itself needs AWS, but the tool looks a policy's name up offline.
"""

from pathlib import Path

import pytest
import yaml
from iam_check import config
from iam_check.lib.tfPlan import TerraformPlan

CONFIG = Path(__file__).resolve().parents[5] / "infra/policies/iam-validator.yaml"
NAMES: dict[str, str] = yaml.safe_load(CONFIG.read_text())["arnServiceMap"]
# Inline policies always have a name of their own, so these need no default.
NAMED = {"aws_iam_role_policy", "aws_iam_group_policy"}


@pytest.mark.parametrize("kind", sorted(NAMES.keys() - NAMED))
def test_a_policy_without_the_looked_up_attribute_still_gets_a_name(kind: str) -> None:
    """A crash here blocked every apply after a stack's first one."""
    config.load_config_yaml(CONFIG)
    resource = {
        "address": f"{kind}.this",
        "mode": "managed",
        "type": kind,
        "name": "this",
        "values": {},
    }
    plan = TerraformPlan(planned_values={"root_module": {"resources": [resource]}})

    assert plan.getResourceName(f"{kind}.this")

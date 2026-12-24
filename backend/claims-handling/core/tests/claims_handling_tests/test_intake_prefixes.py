"""The code and the stack name the intake bucket's folders alike."""

import re
from pathlib import Path

from claims_handling.domain import IntakePrefix

LOCALS = (
    Path(__file__).parents[5] / "infra/stacks/claims-handling/locals.tf"
).read_text()


def test_the_stack_gives_rights_on_the_prefixes_the_code_uses() -> None:
    """A prefix that only one of them knows is refused, and only once deployed."""
    (block,) = re.findall(r"intake_prefixes = \{(.*?)\}", LOCALS, re.DOTALL)

    assert set(re.findall(r'= "([^"]+)"', block)) == set(IntakePrefix)

"""The gate that keeps every Persona's Claims in the sweeper's reach (#144)."""

import pytest

from staff_users.swept_personas import unswept_personas

PERSONAS = ("persona-analyst", "persona-admin")


def test_a_persona_the_sweeper_does_not_name_is_reported() -> None:
    """Nobody would notice its Claims piling up in `dev`."""
    source = 'TEST_USERNAMES = (\n    "evals-adjuster",\n    "persona-admin",\n)'

    assert unswept_personas(source, PERSONAS) == [
        "persona-analyst is missing from TEST_USERNAMES"
    ]


@pytest.mark.parametrize(
    "source", ["", "TEST_USERNAMES = tuple(personas())", 'TEST_USERNAMES = ("a", b)']
)
def test_a_list_that_is_not_written_out_is_reported(source: str) -> None:
    """A computed list could name a real Adjuster, whose Claims would be deleted."""
    assert unswept_personas(source, PERSONAS) == [
        "TEST_USERNAMES isn't a tuple of written-out names",
    ]

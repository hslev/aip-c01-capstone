"""The Personas' own test users, one for each Persona in the web app's file.

``personas.json`` beside this module is a symlink to the file the Dev Panel reads, so
that there is no second list. Only the Persona token service signs in as these users.
Its stack, infra/stacks/dev-tools, tells it how they and their parameters are named.
"""

import json
from pathlib import Path

from staff_users.directory import StaffUser

_PERSONA_FILE = Path(__file__).with_name("personas.json")


def persona_users() -> tuple[tuple[StaffUser, str], ...]:
    """Each Persona's user, and its password's key below /<project>/<environment>/."""
    return tuple(
        (
            StaffUser(
                username=f"persona-{persona['id']}",
                name=persona["displayName"],
                role=persona["role"],
                region=persona["region"],
                # Reserved (RFC 2606), so no mail to it can ever reach a person.
                email=f"persona-{persona['id']}@example.com",
            ),
            f"personas/{persona['id']}/password",
        )
        for persona in json.loads(_PERSONA_FILE.read_text())
    )


__all__ = ["persona_users"]

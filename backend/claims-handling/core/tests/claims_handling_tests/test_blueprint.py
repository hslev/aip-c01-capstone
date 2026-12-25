"""The Bedrock Data Automation blueprint generated from the field definition."""

import json
from typing import TYPE_CHECKING, Any

from claims_handling.adapters.bda import blueprint
from claims_handling.domain import FieldKey

if TYPE_CHECKING:
    from collections.abc import Iterator

type Schema = dict[str, Any]

# From "Amazon Bedrock Data Automation limits" and its price list.
MAX_FIELDS_IN_BASE_PRICE = 30
MAX_CHARACTERS = 100_000
MAX_NAME = 60
MAX_INSTRUCTION = 600


def _leaves(
    schema: Schema, definitions: dict[str, Schema], prefix: str = ""
) -> Iterator[tuple[str, Schema]]:
    properties: dict[str, Schema] = schema["properties"]
    for name, leaf in properties.items():
        if "$ref" in leaf:
            group = definitions[leaf["$ref"].removeprefix("#/definitions/")]
            yield from _leaves(group, definitions, f"{prefix}{name}.")
        else:
            yield prefix + name, leaf


def _all_leaves() -> dict[str, Schema]:
    document: Schema = blueprint()
    return dict(_leaves(document, document["definitions"]))


def test_the_blueprint_asks_for_every_field_and_nothing_else() -> None:
    """A field it doesn't ask for would come back blank on every document."""
    assert list(_all_leaves()) == list(FieldKey)


def test_the_blueprint_stays_inside_the_documented_limits() -> None:
    """AWS refuses a larger one at apply; above 30 fields each page costs more."""
    leaves = _all_leaves()

    assert len(leaves) <= MAX_FIELDS_IN_BASE_PRICE
    assert len(json.dumps(blueprint())) <= MAX_CHARACTERS
    for path, leaf in leaves.items():
        assert len(path) <= MAX_NAME
        assert "/" not in path
        assert len(str(leaf["instruction"])) <= MAX_INSTRUCTION


def test_only_the_signature_is_judged_and_all_else_is_copied() -> None:
    """The raw text has to be the document's own; no printed word says "signed"."""
    inferred = {
        path: leaf["type"]
        for path, leaf in _all_leaves().items()
        if leaf["inferenceType"] != "explicit"
    }

    assert inferred == {"signature_present": "boolean"}


def test_a_choice_names_every_option_of_the_form() -> None:
    """The answer must be one of the printed texts, or it can't be normalised."""
    instruction = str(_all_leaves()["occupancy"]["instruction"])

    assert "Owner-occupied (principal residence)" in instruction
    assert "Tenant-occupied" in instruction

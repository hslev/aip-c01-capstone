"""The blueprint: the field definition in Bedrock Data Automation's own words.

``scripts/export_blueprint.py`` writes it to the claims-handling stack, which
creates it in AWS.
"""

from typing import TYPE_CHECKING

from claims_handling.domain import FIELD_DEFINITIONS, FieldKind

if TYPE_CHECKING:
    from claims_handling.domain import FieldDefinition


def blueprint() -> dict[str, object]:
    """Build the JSON schema BDA takes. A dotted key becomes a field in a group."""
    properties: dict[str, object] = {}
    groups: dict[str, dict[str, object]] = {}
    for definition in FIELD_DEFINITIONS:
        group, _, name = definition.key.value.rpartition(".")
        if not group:
            properties[name] = _leaf(definition)
            continue
        properties.setdefault(group, {"$ref": f"#/definitions/{group}"})
        groups.setdefault(group, {})[name] = _leaf(definition)
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "class": "NFIP Proof of Loss",
        "description": "A policyholder's signed, sworn statement of a flood loss and "
        "the amount claimed under a National Flood Insurance Program policy.",
        "type": "object",
        "definitions": {
            name: {"type": "object", "properties": fields}
            for name, fields in groups.items()
        },
        "properties": properties,
    }


def _leaf(definition: FieldDefinition) -> dict[str, str]:
    instruction = definition.instruction
    if definition.choices:
        options = "; ".join(choice.printed for choice in definition.choices)
        instruction = f"{instruction} One of: {options}."
    # Everything else is copied as printed, so that `raw` is the document's text.
    judged = definition.kind is FieldKind.YES_NO
    return {
        "type": "boolean" if judged else "string",
        "inferenceType": "inferred" if judged else "explicit",
        "instruction": instruction,
    }

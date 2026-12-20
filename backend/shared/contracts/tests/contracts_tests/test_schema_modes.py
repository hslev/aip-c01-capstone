"""A committed schema must describe what consumers receive, not only what we accept."""

from typing import TYPE_CHECKING

import pytest

from contracts import EVENT_SCHEMAS

if TYPE_CHECKING:
    from pydantic import BaseModel


@pytest.mark.parametrize(("name", "model"), EVENT_SCHEMAS.items())
def test_validation_schema_equals_serialization_schema(
    name: str, model: type[BaseModel]
) -> None:
    """Types like Decimal export differently per mode, so the schema would lie."""
    validation = model.model_json_schema(mode="validation")
    serialization = model.model_json_schema(mode="serialization")

    assert validation == serialization, name

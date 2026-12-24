"""Published languages: events between contexts, and each public HTTP API."""

from typing import TYPE_CHECKING

from contracts.example import ExampleEventV1

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import BaseModel

# Every published event model, keyed by its committed schema's file stem
# (`schemas/<stem>.json`). `gen` exports exactly these; a new event adds itself.
EVENT_SCHEMAS: Mapping[str, type[BaseModel]] = {
    "example.v1": ExampleEventV1,  # PLACEHOLDER: #12 replaces it with claim_settled.v1
}

__all__ = ["EVENT_SCHEMAS", "ExampleEventV1"]

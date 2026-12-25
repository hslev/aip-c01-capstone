"""Published languages: events, what a socket sends, and each public HTTP API."""

from typing import TYPE_CHECKING

from contracts.claims_handling.live import ClaimChangedV1
from contracts.example import ExampleEventV1

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import BaseModel

# Every published message, keyed by its committed schema's file stem
# (`schemas/<stem>.json`): the events between contexts, and what the site's socket
# sends. `gen` exports exactly these; a new one adds itself.
EVENT_SCHEMAS: Mapping[str, type[BaseModel]] = {
    "claim_changed.v1": ClaimChangedV1,
    "example.v1": ExampleEventV1,  # PLACEHOLDER: #12 replaces it with claim_settled.v1
}

__all__ = ["EVENT_SCHEMAS", "ClaimChangedV1", "ExampleEventV1"]

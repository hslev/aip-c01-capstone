"""PLACEHOLDER for #12: delete this module when ClaimSettledV1 lands.

A throwaway event that exists only so the gen, gen-check and compat-check
pipeline has a real schema to work on. Nothing publishes or consumes it.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ExampleEventV1(BaseModel):
    """Placeholder event shaped by the contract rules (#41), with no domain meaning."""

    # Frozen: an event is a fact. extra="ignore": consumers are tolerant readers.
    model_config = ConfigDict(frozen=True, extra="ignore")

    schema_version: Literal[1] = 1
    example_id: UUID
    amount_cents: int

"""PLACEHOLDER for #12: delete this module when ClaimSettledV1 lands."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ExampleEventV1(BaseModel):
    """Placeholder event with a constrained Decimal field."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    schema_version: Literal[1] = 1
    example_id: UUID
    amount_cents: int
    rate: Decimal = Field(max_digits=5, decimal_places=2)

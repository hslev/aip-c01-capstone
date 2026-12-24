"""Planted: a request that tolerates what it doesn't know."""

from pydantic import BaseModel, ConfigDict


class PlantedRequest(BaseModel):
    """A request body."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    name: str

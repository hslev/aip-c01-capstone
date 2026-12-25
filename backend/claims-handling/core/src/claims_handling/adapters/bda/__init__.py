"""Bedrock Data Automation: reads the fields of an uploaded Proof of Loss."""

from claims_handling.adapters.bda.blueprint import blueprint
from claims_handling.adapters.bda.extractor import (
    BdaExtractor,
    connect_to_data_automation,
)

__all__ = ["BdaExtractor", "blueprint", "connect_to_data_automation"]

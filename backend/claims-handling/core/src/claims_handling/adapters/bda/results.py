"""The files a BDA job writes, read as the field definition's readings.

``job_metadata.json`` says per document whether the blueprint matched, and where its
custom output is. That one holds the values in ``inference_result`` and, in the same
nesting, how sure BDA is and where on the page it looked in ``explainability_info``.
A malformed file raises whatever Python does; ``BdaExtractor`` translates it.
"""

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from claims_handling.domain import (
    FIELD_DEFINITIONS,
    Box,
    NotAProofOfLossError,
    Reading,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from claims_handling.domain import FieldKey


def find_custom_output(metadata: Mapping[str, Any]) -> str:
    """The URI of the document's custom output.

    Raises:
        NotAProofOfLossError: the blueprint doesn't fit the document.
    """
    for asset in metadata["output_metadata"]:
        for segment in asset["segment_metadata"]:
            if segment.get("custom_output_status") == "MATCH":
                return str(segment["custom_output_path"])
    raise NotAProofOfLossError


def read_custom_output(output: Mapping[str, Any]) -> dict[FieldKey, Reading]:
    """One reading per field that BDA found something for."""
    values = output["inference_result"]
    explained = output["explainability_info"][0]
    readings: dict[FieldKey, Reading] = {}
    for definition in FIELD_DEFINITIONS:
        path = definition.key.value.split(".")
        raw = _as_text(_at(values, path))
        if raw is None:
            continue
        info = _at(explained, path) or {}
        confidence = info.get("confidence")
        readings[definition.key] = Reading(
            raw=raw,
            confidence=None if confidence is None else Decimal(str(confidence)),
            boxes=tuple(_box(place) for place in info.get("geometry") or ()),
        )
    return readings


def _at(tree: Mapping[str, Any], path: Sequence[str]) -> Any:  # noqa: ANN401 -- a leaf of someone else's JSON (expires 2027-12-31)
    node: Any = tree
    for name in path:
        node = (node or {}).get(name)
    return node


def _as_text(value: object) -> str | None:
    # BDA leaves a field it can't find empty.
    if value is None or value == "":
        return None
    return str(value).lower() if isinstance(value, bool) else str(value)


def _box(place: Mapping[str, Any]) -> Box:
    box = place["boundingBox"]
    return Box(
        page=int(place["page"]),
        left=float(box["left"]),
        top=float(box["top"]),
        width=float(box["width"]),
        height=float(box["height"]),
    )

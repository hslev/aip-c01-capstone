"""The files a BDA job writes, read as the field definition's readings.

``job_metadata.json`` says per document whether the blueprint matched, and where its
outputs are. The custom one holds the values in ``inference_result`` and, in the same
nesting, how sure BDA is and where on the page it looked in ``explainability_info``.
The standard one holds the text. A malformed file raises whatever Python does;
``BdaExtractor`` translates it.
"""

from contextlib import suppress
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from claims_handling.domain import (
    FIELD_DEFINITIONS,
    Box,
    FieldKey,
    InvalidBoxError,
    NotAProofOfLossError,
    Reading,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping, Sequence

# What only a Proof of Loss says. An invoice or a letter about the same policy may have
# every other field: who, where, a total, a signature and its date.
_ABOUT_THE_LOSS = frozenset(
    {
        FieldKey.DATE_OF_LOSS,
        FieldKey.CAUSE_OF_LOSS,
        FieldKey.BUILDING_TYPE,
        FieldKey.OCCUPANCY,
        FieldKey.COVERAGE_A_AMOUNT_OF_COVERAGE,
        FieldKey.COVERAGE_A_DEDUCTIBLE,
        FieldKey.COVERAGE_A_AMOUNT_CLAIMED,
        FieldKey.COVERAGE_B_AMOUNT_OF_COVERAGE,
        FieldKey.COVERAGE_B_DEDUCTIBLE,
        FieldKey.COVERAGE_B_AMOUNT_CLAIMED,
    }
)


def find_outputs(metadata: Mapping[str, Any]) -> Mapping[str, Any]:
    """The entry that says where the document's outputs are.

    Raises:
        NotAProofOfLossError: the blueprint doesn't fit the document.
    """
    for asset in metadata["output_metadata"]:
        for segment in asset["segment_metadata"]:
            if segment.get("custom_output_status") == "MATCH":
                return segment
    raise NotAProofOfLossError


def read_custom_output(output: Mapping[str, Any]) -> dict[FieldKey, Reading]:
    """One reading per field that BDA found something for.

    Raises:
        NotAProofOfLossError: none is about the loss. BDA reports a match with the
            project's only blueprint, at confidence 1, for an invoice too.
    """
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
            boxes=tuple(_boxes(info.get("geometry") or ())),
        )
    if not readings.keys() & _ABOUT_THE_LOSS:
        raise NotAProofOfLossError
    return readings


def read_standard_output(output: Mapping[str, Any]) -> str:
    """The text of every page, in page order; blank when there is none."""
    pages = sorted(output["pages"], key=lambda page: page["page_index"])
    texts: list[str] = [page["representation"]["markdown"] for page in pages]
    return "\n".join(texts)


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


def _boxes(geometry: Iterable[Mapping[str, Any]]) -> Iterator[Box]:
    """Leave out a place off the page: only a highlight is lost, not the field."""
    for place in geometry:
        with suppress(InvalidBoxError):
            yield _box(place)


def _box(place: Mapping[str, Any]) -> Box:
    box = place["boundingBox"]
    return Box(
        page=int(place["page"]),
        left=float(box["left"]),
        top=float(box["top"]),
        width=float(box["width"]),
        height=float(box["height"]),
    )

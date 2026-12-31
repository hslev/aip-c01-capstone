"""Was the one thing made wrong on a document noticed, and nothing else?"""

from typing import TYPE_CHECKING

from evals.comparison import Outcome, compare
from evals.review import fields_read

if TYPE_CHECKING:
    from contracts.claims_handling.api import ClaimDetail
    from evals.golden_set import DefectKind, GoldenCase

_EXPECTED_WARNING: dict[DefectKind, str] = {
    "net_mismatch": "net_amount_mismatch",
    "over_coverage": "claimed_above_coverage",
    "signed_before_loss": "signed_before_loss",
    "unsigned": "unsigned",
}


def handling_failure(
    case: GoldenCase, detail: ClaimDetail, *, first_claim_number: str | None
) -> str | None:
    """What went wrong, without any value from the document, or None.

    Args:
        case: the document.
        detail: its Claim in Awaiting Review.
        first_claim_number: the Claim of the case this one duplicates, if any.
    """
    if case.record.document_kind == "decoy":
        return _decoy_failure(detail)
    if detail.extraction_failure is not None:
        return f"no field was read: {detail.extraction_failure}"
    return _duplicate_failure(case, detail, first_claim_number) or _defect_failure(
        case, detail
    )


def _decoy_failure(detail: ClaimDetail) -> str | None:
    if detail.extraction_failure != "not_a_proof_of_loss":
        return f"the decoy's extraction failure is {detail.extraction_failure}"
    if any(field.normalised is not None for field in detail.fields):
        return "fields were read from the decoy"
    return None


def _duplicate_failure(
    case: GoldenCase, detail: ClaimDetail, first_claim_number: str | None
) -> str | None:
    found = detail.likely_duplicate
    if case.duplicate_of is None:
        return None if found is None else "flagged as a Likely Duplicate, but isn't one"
    if first_claim_number is None:
        return f"{case.duplicate_of} has no Claim to be a Likely Duplicate of"
    if found is None or found.claim_number != first_claim_number:
        return f"not flagged as a Likely Duplicate of {case.duplicate_of}"
    return None


def _defect_failure(case: GoldenCase, detail: ClaimDetail) -> str | None:
    defect = case.record.defect
    if defect is None:
        return None
    read = fields_read(detail)
    if defect.kind in {"missing", "unparsable"}:
        for key in defect.fields:
            outcome = compare(key, case.record.fields[key], read.get(key))
            if outcome is not Outcome.CORRECT_BLANK:
                return f"{key} is {outcome}, not {Outcome.CORRECT_BLANK}"
    if defect.kind == "unsigned":
        signature = read.get("signature_present")
        if signature is None or signature.normalised != "false":
            return "not noticed that the signature is missing"
    expected = _EXPECTED_WARNING.get(defect.kind)
    if expected is not None:
        warnings = [warning.check for warning in detail.warnings]
        if warnings != [expected]:
            return f"the warnings are {warnings}, not exactly {expected}"
    return None

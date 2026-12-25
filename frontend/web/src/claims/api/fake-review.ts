import { ApiError } from "@/shared/api";

import {
  type ClaimDetail,
  FIELD_KEYS,
  type FieldKey,
  type ReviewDecisions,
  type ReviewedField,
  type ReviewSubmission,
} from "./claims-api";

// Enough of the API's rules (claims_handling/domain/review.py) to show every answer
// a Review can get. What counts as readable is far simpler here.
const READABLE: Partial<Record<FieldKey, RegExp>> = {
  date_of_loss: /^\d{4}-\d{2}-\d{2}$|^\d{1,2}\/\d{1,2}\/\d{4}$/u,
  date_signed: /^\d{4}-\d{2}-\d{2}$|^\d{1,2}\/\d{1,2}\/\d{4}$/u,
  net_amount_claimed: /^\$?[\d,]+(?:\.\d{2})?$/u,
  "coverage_b.amount_claimed": /^\$?[\d,]+(?:\.\d{2})?$/u,
};

type Outcome = ReviewedField | "undecided" | "required" | "unparsable";

function review(claim: ClaimDetail, field: FieldKey, decisions: ReviewDecisions): Outcome {
  const decision = decisions[field];
  if (decision === undefined) {
    return "undecided";
  }
  const read = claim.fields.find((value) => value.field === field && value.normalised !== null);
  const value =
    decision.decision === "accept" ? (read?.normalised ?? null) : decision.value.trim() || null;
  if (value === null) {
    return claim.requiredFields.includes(field)
      ? "required"
      : { field, decision: decision.decision, value };
  }
  if (decision.decision === "correct" && READABLE[field]?.test(value) === false) {
    return "unparsable";
  }
  return { field, decision: decision.decision, value };
}

// Every field with its final value, or a refusal that names each field in the way.
export function reviewFields(
  claim: ClaimDetail,
  { uploadId, decisions, isDuplicateAcknowledged }: ReviewSubmission,
): readonly ReviewedField[] {
  if (claim.state !== "awaiting_review" || claim.uploadId !== uploadId) {
    throw new ApiError({ kind: "Conflict" });
  }
  const outcomes = FIELD_KEYS.map((field) => [field, review(claim, field, decisions)] as const);
  const errors = outcomes.flatMap(([field, outcome]) =>
    typeof outcome === "string" ? [{ path: `/fields/${field}`, code: outcome }] : [],
  );
  if (claim.likelyDuplicate !== null && !isDuplicateAcknowledged) {
    errors.push({ path: "/duplicate_acknowledged", code: "required" });
  }
  if (errors.length > 0) {
    throw new ApiError({ kind: "InvalidInput", errors });
  }
  return outcomes.flatMap(([, outcome]) => (typeof outcome === "string" ? [] : [outcome]));
}

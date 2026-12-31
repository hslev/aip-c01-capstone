import type { PageArea } from "@/shared/pdf";

import type { ClaimDetail, ClaimField, ClaimWarning, FieldKey } from "../api/claims-api";
import { FIELD_KEYS } from "../api/claims-api";

export { FIELD_KEYS } from "../api/claims-api";
export type { FieldDecision, ReviewDecisions } from "../api/claims-api";
export { useReviewDraft, useReviewProgress } from "../state/review-drafts";

// Below this, a value is shown to the Adjuster as one to look at (#101). The one place
// that says so.
export const LOW_CONFIDENCE = 0.8;

export type AttentionReason =
  | "unparsable"
  | "required"
  | "low_confidence"
  | "contradiction"
  | "sworn_statement"
  | "differs_from_form";

// One field of a Claim as its Review shows it.
export type ReviewRow = {
  readonly field: FieldKey;
  // As the document says it, and as somebody typed it when the Claim was opened.
  readonly written: string | null;
  readonly typed: string | null;
  // What keeping the typed value means, where the document says something else; null
  // where the two agree or only one of them says anything.
  readonly typedInstead: string | null;
  // What accepting the field settles on; null leaves it blank.
  readonly value: string | null;
  readonly confidence: number | null;
  readonly boxes: readonly PageArea[];
  readonly isRequired: boolean;
  // Why it needs attention; empty if it doesn't.
  readonly reasons: readonly AttentionReason[];
};

function valueFrom(
  { fields }: ClaimDetail,
  field: FieldKey,
  origin: ClaimField["origin"],
): ClaimField | undefined {
  return fields.find((value) => value.field === field && value.origin === origin);
}

// The typed value, if the document says something else. Written differently but meaning
// the same isn't something else.
function typedAgainst(read: ClaimField | undefined, typed: ClaimField | undefined): string | null {
  const [said, entered] = [read?.normalised ?? null, typed?.normalised ?? null];
  return said === null || said === entered ? null : entered;
}

// These say what is wrong with the sworn statement; every other warning is about values
// that contradict each other.
const SWORN_STATEMENT: ReadonlySet<ClaimWarning["check"]> = new Set([
  "signed_late",
  "unsigned",
  "undated",
]);

function toRow(claim: ClaimDetail, field: FieldKey): ReviewRow {
  const read = valueFrom(claim, field, "extraction");
  const typed = valueFrom(claim, field, "form");
  // The document counts, and what was typed only where it says nothing readable: the
  // API accepts a field by the same rule.
  const value = read?.normalised ?? typed?.normalised ?? null;
  const confidence = read?.confidence ?? null;
  const isRequired = claim.requiredFields.includes(field);
  const typedInstead = typedAgainst(read, typed);
  const checks = claim.warnings
    .filter(({ fields }) => fields.includes(field))
    .map(({ check }) => check);
  const reasons: readonly (readonly [AttentionReason, boolean])[] = [
    ["unparsable", typeof read?.raw === "string" && read.normalised === null],
    ["required", isRequired && value === null],
    ["low_confidence", confidence !== null && confidence < LOW_CONFIDENCE],
    ["contradiction", checks.some((check) => !SWORN_STATEMENT.has(check))],
    ["sworn_statement", checks.some((check) => SWORN_STATEMENT.has(check))],
    ["differs_from_form", typedInstead !== null],
  ];
  return {
    field,
    written: read?.raw ?? null,
    typed: typed?.raw ?? null,
    typedInstead,
    value,
    confidence,
    boxes: read?.boxes ?? [],
    isRequired,
    reasons: reasons.flatMap(([reason, applies]) => (applies ? [reason] : [])),
  };
}

// Every field to review, in the order of the form, known or not.
export function reviewRows(claim: ClaimDetail): readonly ReviewRow[] {
  return FIELD_KEYS.map((field) => toRow(claim, field));
}

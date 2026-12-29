import { callerId } from "@/shared/auth";

import type { ClaimField, FieldKey } from "./claims-api";
import { EXTRACTED_FIELDS, type FakeClaim } from "./fake-claims-api";

// The Reviewed Claim has a document and a policy of its own, so that only the other two
// look alike.
const NOVAKS: Partial<Record<FieldKey, string>> = {
  policy_number: "FL55120846",
  policyholder_name: "Ida Novak",
  email: "ida.novak@example.com",
};

function novaks(read: ClaimField): ClaimField {
  const value = NOVAKS[read.field];
  return value === undefined ? read : { ...read, raw: value, normalised: value };
}

const NOVAK_FIELDS: readonly ClaimField[] = EXTRACTED_FIELDS.map(novaks);

// What demo mode starts with, newest first. The owners are Personas
// (src/shared/persona/personas.json), which the test beside this file checks.
export const SAMPLE_CLAIMS: readonly FakeClaim[] = [
  {
    id: "demo-3",
    owner: callerId("adjuster-tx"),
    claimNumber: "CLM-2026-000003",
    state: "awaiting_review",
    policyholderName: "Marisol Vance",
    likelyDuplicate: { claimNumber: "CLM-2026-000001", opener: "Adjuster (FL)" },
  },
  {
    id: "demo-2",
    owner: callerId("adjuster-fl"),
    claimNumber: "CLM-2026-000002",
    state: "reviewed",
    policyholderName: "Ida Novak",
    fields: NOVAK_FIELDS,
    reviewed: NOVAK_FIELDS.map(({ field, normalised }) =>
      // Nobody could read this one.
      field === "coverage_b.amount_claimed"
        ? { field, decision: "correct", value: "12480.00" }
        : { field, decision: "accept", value: normalised },
    ),
  },
  {
    id: "demo-1",
    owner: callerId("adjuster-fl"),
    claimNumber: "CLM-2026-000001",
    state: "awaiting_review",
    policyholderName: "Marisol Vance",
  },
];

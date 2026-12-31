import type { ClaimDetail, ClaimWarning, ExtractionFailure, FieldKey } from "../hooks/use-claim";
import type { AttentionReason } from "../hooks/use-review";
import { POLICY_NUMBER_HELP } from "./field-names";

export const REASON_TEXT: Record<AttentionReason, string> = {
  unparsable: "Can't be read",
  required: "Required, but blank",
  low_confidence: "Low confidence",
  contradiction: "Doesn't fit another field",
  sworn_statement: "See the warning above",
  differs_from_form: "Differs from what was typed",
};

export const EXTRACTION_FAILURE_TEXT: Record<ExtractionFailure, string> = {
  not_a_pdf: "The file isn't a PDF that can be opened.",
  too_many_pages: "The document has more than 5 pages.",
  not_a_proof_of_loss: "The document doesn't look like a Proof of Loss.",
  failed: "Something went wrong while the document was being read.",
};

const DAY_MS = 24 * 60 * 60 * 1000;

// What the Review settled on. Until there is one: what the document says, or what was
// typed where it says nothing readable, as the API has it.
function valueOf({ reviewed, fields }: ClaimDetail, field: FieldKey): string | null {
  const settled = reviewed.find((value) => value.field === field);
  if (settled !== undefined) {
    return settled.value;
  }
  const from = (origin: "extraction" | "form") =>
    fields.find((value) => value.field === field && value.origin === origin)?.normalised;
  return from("extraction") ?? from("form") ?? null;
}

function signedAfter(claim: ClaimDetail): string {
  const signed = Date.parse(valueOf(claim, "date_signed") ?? "");
  const lost = Date.parse(valueOf(claim, "date_of_loss") ?? "");
  const days = (signed - lost) / DAY_MS;
  return Number.isNaN(days) ? "more than 60 days" : `${days} days`;
}

export function warningText({ check, fields }: ClaimWarning, claim: ClaimDetail): string {
  switch (check) {
    case "net_amount_mismatch":
      return "The net amount claimed isn't the sum of the amounts claimed for building and contents.";
    case "claimed_above_coverage":
      return fields.includes("coverage_a.amount_claimed")
        ? "The amount claimed for the building is above its coverage."
        : "The amount claimed for the contents is above its coverage.";
    case "signed_before_loss":
      return "The form was signed before the date of loss.";
    case "signed_late":
      return `Signed ${signedAfter(claim)} after the loss. The Policy allows 60 unless FEMA extended the deadline.`;
    case "unsigned":
      return "No signature found. The Policy requires a signed, sworn statement.";
    case "undated":
      return "No signing date, so the 60-day deadline can't be checked.";
    default:
      return check satisfies never;
  }
}

const AMOUNT_HELP = "Enter an amount, for example 12,480.00.";
const DATE_HELP = "Enter a date, for example 04/29/2026.";

const UNPARSABLE_HELP: { readonly [field in FieldKey]?: string } = {
  policy_number: POLICY_NUMBER_HELP,
  property_zip: "Enter five digits, for example 33901.",
  phone: "Enter ten digits, for example (239) 555-0101.",
  email: "Enter an e-mail address, for example name@example.com.",
  date_of_loss: DATE_HELP,
  date_signed: DATE_HELP,
  "coverage_a.amount_of_coverage": AMOUNT_HELP,
  "coverage_a.deductible": AMOUNT_HELP,
  "coverage_a.amount_claimed": AMOUNT_HELP,
  "coverage_b.amount_of_coverage": AMOUNT_HELP,
  "coverage_b.deductible": AMOUNT_HELP,
  "coverage_b.amount_claimed": AMOUNT_HELP,
  net_amount_claimed: AMOUNT_HELP,
};

// What the Adjuster can do about a field the API refused.
export function refusalText(field: FieldKey, code: string): string {
  switch (code) {
    case "undecided":
      return "Accept or correct this field.";
    case "required":
      return "This field can't be blank.";
    case "string_too_long":
      return "This is too long. Use at most 500 characters.";
    default:
      return UNPARSABLE_HELP[field] ?? "This can't be accepted. Check the value.";
  }
}

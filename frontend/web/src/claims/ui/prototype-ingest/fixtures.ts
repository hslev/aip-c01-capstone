// PROTOTYPE (throwaway, branch prototype/upload-review-screens): fixtures for
// "Prototype: upload and review screens" (#101). Field list from the
// blueprint-fields ticket (#97); lifecycle and review rules from #96.

export type FieldKind = "text" | "money" | "date" | "enum" | "bool";
export type Required = "open" | "submit" | null;

export type FieldDef = {
  readonly key: string;
  readonly label: string;
  readonly group: "Identity" | "Loss" | "Money" | "Attestation";
  readonly kind: FieldKind;
  readonly required: Required;
  readonly options?: readonly string[];
};

// Page-relative box, 0–1, as BDA returns it.
export type Box = {
  readonly x: number;
  readonly y: number;
  readonly w: number;
  readonly h: number;
};

export type Extraction = {
  readonly raw: string;
  // Normalised value, "" when it couldn't be parsed (the raw is kept).
  readonly value: string;
  readonly confidence: number;
  readonly box: Box;
};

const CAUSES = [
  "Surface-water accumulation or runoff",
  "Overflow of inland or tidal waters",
  "Mudflow",
  "Water containment system break",
  "Land collapse/subsidence along a shore",
  "No flood damage (loss avoidance only)",
];
const BUILDING_TYPES = [
  "Single-family dwelling",
  "2–4 family building",
  "Multi-family (5+) building",
  "Multi-family (mixed-use) building",
  "Condominium building",
  "Non-residential (business)",
  "Non-residential (other)",
];
const OCCUPANCIES = [
  "Owner-occupied (principal residence)",
  "Owner-occupied (seasonal residence)",
  "Owner-occupied (commercial use)",
  "Owner-occupied (municipal use)",
  "Owner-unoccupied",
  "Tenant-occupied",
];

export const FIELDS: readonly FieldDef[] = [
  {
    key: "policy_number",
    label: "Policy number",
    group: "Identity",
    kind: "text",
    required: "open",
  },
  {
    key: "policyholder_name",
    label: "Policyholder",
    group: "Identity",
    kind: "text",
    required: "submit",
  },
  { key: "property_street", label: "Street", group: "Identity", kind: "text", required: null },
  { key: "property_city", label: "City", group: "Identity", kind: "text", required: null },
  {
    key: "property_state",
    label: "Region (state)",
    group: "Identity",
    kind: "text",
    required: "open",
  },
  { key: "property_zip", label: "ZIP", group: "Identity", kind: "text", required: null },
  { key: "phone", label: "Phone", group: "Identity", kind: "text", required: null },
  { key: "email", label: "Email", group: "Identity", kind: "text", required: null },
  { key: "date_of_loss", label: "Date of loss", group: "Loss", kind: "date", required: "open" },
  {
    key: "cause_of_loss",
    label: "Cause of loss",
    group: "Loss",
    kind: "enum",
    required: null,
    options: CAUSES,
  },
  {
    key: "building_type",
    label: "Building type",
    group: "Loss",
    kind: "enum",
    required: null,
    options: BUILDING_TYPES,
  },
  {
    key: "occupancy",
    label: "Ownership / use",
    group: "Loss",
    kind: "enum",
    required: null,
    options: OCCUPANCIES,
  },
  {
    key: "coverage_a.amount_of_coverage",
    label: "A · Building coverage",
    group: "Money",
    kind: "money",
    required: null,
  },
  {
    key: "coverage_a.deductible",
    label: "A · Deductible",
    group: "Money",
    kind: "money",
    required: null,
  },
  {
    key: "coverage_a.amount_claimed",
    label: "A · Amount claimed",
    group: "Money",
    kind: "money",
    required: null,
  },
  {
    key: "coverage_b.amount_of_coverage",
    label: "B · Contents coverage",
    group: "Money",
    kind: "money",
    required: null,
  },
  {
    key: "coverage_b.deductible",
    label: "B · Deductible",
    group: "Money",
    kind: "money",
    required: null,
  },
  {
    key: "coverage_b.amount_claimed",
    label: "B · Amount claimed",
    group: "Money",
    kind: "money",
    required: null,
  },
  {
    key: "net_amount_claimed",
    label: "Net amount claimed",
    group: "Money",
    kind: "money",
    required: "submit",
  },
  { key: "signature_present", label: "Signed", group: "Attestation", kind: "bool", required: null },
  { key: "date_signed", label: "Date signed", group: "Attestation", kind: "date", required: null },
];

// Where each field sits on the specimen page (matches document.tsx).
export const BOXES: Record<string, Box> = {
  policy_number: { x: 0.06, y: 0.135, w: 0.26, h: 0.04 },
  policyholder_name: { x: 0.36, y: 0.135, w: 0.58, h: 0.04 },
  property_street: { x: 0.06, y: 0.205, w: 0.44, h: 0.04 },
  property_city: { x: 0.52, y: 0.205, w: 0.2, h: 0.04 },
  property_state: { x: 0.74, y: 0.205, w: 0.08, h: 0.04 },
  property_zip: { x: 0.84, y: 0.205, w: 0.1, h: 0.04 },
  phone: { x: 0.06, y: 0.275, w: 0.3, h: 0.04 },
  email: { x: 0.38, y: 0.275, w: 0.56, h: 0.04 },
  date_of_loss: { x: 0.06, y: 0.365, w: 0.22, h: 0.04 },
  cause_of_loss: { x: 0.3, y: 0.365, w: 0.64, h: 0.04 },
  building_type: { x: 0.06, y: 0.455, w: 0.42, h: 0.04 },
  occupancy: { x: 0.52, y: 0.455, w: 0.42, h: 0.04 },
  "coverage_a.amount_of_coverage": { x: 0.3, y: 0.575, w: 0.2, h: 0.035 },
  "coverage_a.deductible": { x: 0.52, y: 0.575, w: 0.2, h: 0.035 },
  "coverage_a.amount_claimed": { x: 0.74, y: 0.575, w: 0.2, h: 0.035 },
  "coverage_b.amount_of_coverage": { x: 0.3, y: 0.625, w: 0.2, h: 0.035 },
  "coverage_b.deductible": { x: 0.52, y: 0.625, w: 0.2, h: 0.035 },
  "coverage_b.amount_claimed": { x: 0.74, y: 0.625, w: 0.2, h: 0.035 },
  net_amount_claimed: { x: 0.74, y: 0.675, w: 0.2, h: 0.035 },
  signature_present: { x: 0.06, y: 0.86, w: 0.5, h: 0.06 },
  date_signed: { x: 0.62, y: 0.86, w: 0.32, h: 0.06 },
};

type Row = readonly [raw: string, value: string, confidence: number];

const CLEAN: Record<string, Row> = {
  policy_number: ["FL-0482 1937", "FL04821937", 0.97],
  policyholder_name: ["Maria T. Alvarez", "Maria T. Alvarez", 0.94],
  property_street: ["1427 Bayou Ridge Dr", "1427 Bayou Ridge Dr", 0.91],
  property_city: ["Slidell", "Slidell", 0.95],
  property_state: ["LA", "LA", 0.98],
  property_zip: ["70458-2210", "70458", 0.96],
  phone: ["(985) 555-0143", "9855550143", 0.88],
  email: ["M.Alvarez@example.com", "m.alvarez@example.com", 0.62],
  date_of_loss: ["08/29/2026", "2026-08-29", 0.93],
  cause_of_loss: ["Overflow of inland or tidal waters", "Overflow of inland or tidal waters", 0.71],
  building_type: ["Residential single-family dwelling", "Single-family dwelling", 0.89],
  occupancy: ["Owner-occupied (principal residence)", "Owner-occupied (principal residence)", 0.67],
  "coverage_a.amount_of_coverage": ["$250,000.00", "250000.00", 0.95],
  "coverage_a.deductible": ["$2,000.00", "2000.00", 0.9],
  "coverage_a.amount_claimed": ["$84,310.00", "84310.00", 0.92],
  "coverage_b.amount_of_coverage": ["$100,000.00", "100000.00", 0.94],
  "coverage_b.deductible": ["$2,000.00", "2000.00", 0.88],
  "coverage_b.amount_claimed": ["$18,440.00", "18440.00", 0.83],
  net_amount_claimed: ["$102,570.00", "102570.00", 0.86],
  signature_present: ["(signature)", "true", 0.99],
  date_signed: ["09/14/2026", "2026-09-14", 0.9],
};

// Opened by form; the form said LA, the document reads MS; one amount is
// unreadable; a Likely Duplicate exists.
const DUPLICATE: Record<string, Row> = {
  ...CLEAN,
  property_state: ["MS", "MS", 0.58],
  "coverage_b.amount_claimed": ["$18,4?0.00", "", 0.41],
  net_amount_claimed: ["$102,750.00", "102750.00", 0.9],
  policyholder_name: ["", "", 0],
};

export type ScenarioKey = "clean" | "duplicate" | "failed";

export type Scenario = {
  readonly key: ScenarioKey;
  readonly label: string;
  readonly openedVia: "form" | "upload";
  readonly formValues: Record<string, string> | null;
  readonly extraction: Record<string, Extraction> | null;
  readonly failure: string | null;
  readonly duplicate: {
    readonly claimId: string;
    readonly adjuster: string;
    readonly opened: string;
  } | null;
};

function build(rows: Record<string, Row>): Record<string, Extraction> {
  const out: Record<string, Extraction> = {};
  for (const [key, [raw, value, confidence]] of Object.entries(rows)) {
    const box = BOXES[key];
    if (box && raw !== "") out[key] = { raw, value, confidence, box };
  }
  return out;
}

export const SCENARIOS: Record<ScenarioKey, Scenario> = {
  clean: {
    key: "clean",
    label: "Upload, clean read",
    openedVia: "upload",
    formValues: null,
    extraction: build(CLEAN),
    failure: null,
    duplicate: null,
  },
  duplicate: {
    key: "duplicate",
    label: "Form, mismatch + duplicate",
    openedVia: "form",
    formValues: { policy_number: "FL04821937", date_of_loss: "2026-08-29", property_state: "LA" },
    extraction: build(DUPLICATE),
    failure: null,
    duplicate: { claimId: "CLM-2026-00417", adjuster: "J. Okafor", opened: "2026-09-02" },
  },
  failed: {
    key: "failed",
    label: "Upload, extraction failed",
    openedVia: "upload",
    formValues: null,
    extraction: null,
    failure:
      "UpstreamFailed: this document doesn't look like a Proof of Loss (no blueprint matched).",
    duplicate: null,
  },
};

export const CLAIM_ID = "CLM-2026-00523";
export const FILE_NAME = "alvarez-proof-of-loss.pdf";

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

export function display(def: FieldDef, value: string): string {
  if (value === "") return "";
  switch (def.kind) {
    case "money":
      return money.format(Number(value));
    case "bool":
      return value === "true" ? "Yes" : "No";
    case "date":
    case "enum":
    case "text":
      return value;
    default:
      return def.kind satisfies never;
  }
}

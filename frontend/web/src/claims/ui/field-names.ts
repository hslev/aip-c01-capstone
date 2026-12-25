import type { FieldKey } from "../hooks/use-claim";

// Said wherever a policy number is typed: in the form and in the Review.
export const POLICY_NUMBER_HELP = "Enter two letters and eight digits, for example FL12345678.";

// As the Proof of Loss form asks for them.
export const FIELD_NAMES: Record<FieldKey, string> = {
  policy_number: "Policy number",
  policyholder_name: "Policyholder",
  property_street: "Property street",
  property_city: "Property city",
  property_state: "Property state",
  property_zip: "Property ZIP code",
  phone: "Phone",
  email: "Email",
  date_of_loss: "Date of loss",
  cause_of_loss: "Cause of loss",
  building_type: "Building type",
  occupancy: "Occupancy",
  "coverage_a.amount_of_coverage": "Building: amount of coverage",
  "coverage_a.deductible": "Building: deductible",
  "coverage_a.amount_claimed": "Building: amount claimed",
  "coverage_b.amount_of_coverage": "Contents: amount of coverage",
  "coverage_b.deductible": "Contents: deductible",
  "coverage_b.amount_claimed": "Contents: amount claimed",
  net_amount_claimed: "Net amount claimed",
  signature_present: "Signature present",
  date_signed: "Date signed",
};

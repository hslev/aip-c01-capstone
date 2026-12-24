import type { FieldKey } from "../hooks/use-claim";
import { REGION_NAMES } from "./region-names";

// The fields that take one of a few codes, and what the form calls each. The API
// refuses any other (claims_handling/domain/field_definition.py).
export const FIELD_CHOICES: { readonly [field in FieldKey]?: Readonly<Record<string, string>> } = {
  property_state: REGION_NAMES,
  cause_of_loss: {
    surface_water_runoff: "Surface water runoff",
    overflow_of_waters: "Overflow of inland or tidal waters",
    mudflow: "Mudflow",
    containment_failure: "Water containment system failure",
    shore_collapse: "Land collapse along a shore",
    loss_avoidance_only: "No flood damage (loss avoidance only)",
  },
  building_type: {
    single_family: "Single-family dwelling",
    two_to_four_family: "2-4 family building",
    multi_family: "Multi-family building",
    condominium: "Condominium building",
    non_residential: "Non-residential building",
  },
  occupancy: {
    principal_residence: "Owner-occupied (principal residence)",
    seasonal_residence: "Owner-occupied (seasonal residence)",
    owner_commercial: "Owner-occupied (commercial use)",
    owner_municipal: "Owner-occupied (municipal use)",
    owner_unoccupied: "Owner-unoccupied",
    tenant_occupied: "Tenant-occupied",
  },
  signature_present: { true: "Yes", false: "No" },
};

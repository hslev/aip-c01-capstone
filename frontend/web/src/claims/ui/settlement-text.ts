import {
  type FactName,
  type GapFact,
  type ItemField,
  type ItemLocation,
  MOST_ITEMS,
  type SettlementWarning,
} from "../hooks/use-settlement";

export const LOCATION_NAMES: Record<ItemLocation, string> = {
  basement: "Basement",
  below_elevated_floor: "Below elevated floor",
  living_area: "Living area",
  detached_garage: "Detached garage",
  outside: "Outside",
};

export const FACT_NAMES: Record<GapFact, string> = {
  building_type: "Building type",
  occupancy: "Occupancy",
  coverage_a_limit_cents: "Building coverage limit",
  coverage_a_deductible_cents: "Building deductible",
  coverage_b_limit_cents: "Contents coverage limit",
  coverage_b_deductible_cents: "Contents deductible",
};

const COST_HELP = "Enter an amount from $0.01 to $10,000,000.";
const STATED_AMOUNT_HELP = "Enter an amount from $0 to $10,000,000, or leave it blank.";
const CHOICE_HELP = "Choose one of the list.";

// What each field takes, said where a value is refused.
export const ITEM_HELP: Record<ItemField, string> = {
  description: "Say what was damaged, in at most 300 characters.",
  condition_note: "Use at most 300 characters.",
  location: "Choose where it was.",
  replacement_cost_cents: COST_HELP,
  age_years: "Enter whole years from 0 to 150, or leave it blank.",
};

export const FACT_HELP: Record<FactName, string> = {
  full_replacement_cost_cents: "Enter an amount from $0.01 to $10,000,000, or leave it blank.",
  below_floor_limits: CHOICE_HELP,
  building_type: CHOICE_HELP,
  occupancy: CHOICE_HELP,
  coverage_a_limit_cents: STATED_AMOUNT_HELP,
  coverage_a_deductible_cents: STATED_AMOUNT_HELP,
  coverage_b_limit_cents: STATED_AMOUNT_HELP,
  coverage_b_deductible_cents: STATED_AMOUNT_HELP,
};

const CENTS_PER_DOLLAR = 100;

// Without cents where there are none. The fields that take money read this form too.
export function money(cents: number): string {
  const digits = cents % CENTS_PER_DOLLAR === 0 ? 0 : 2;
  const dollars = (cents / CENTS_PER_DOLLAR).toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return `$${dollars}`;
}

export function sheetTotal(items: readonly { replacement_cost_cents: number }[]): string {
  const total = items.reduce((sum, item) => sum + item.replacement_cost_cents, 0);
  return `${items.length} of at most ${MOST_ITEMS} items · ${money(total)} to replace`;
}

export function settlementWarningText({ check }: SettlementWarning): string {
  switch (check) {
    case "loss_avoidance_only":
      return "Loss avoidance. The cause of loss is loss avoidance only. A recommendation doesn't cover those costs.";
    case "condominium_as_one_unit":
      return "Condominium. Treated as a single unit. Confirm that the Policy insures one unit, not the building.";
    case "underinsured":
      return "Underinsured house. We use actual cash value. The Policy's proportional rule may pay more, so this total can be too low.";
    case "building_not_insured":
      return "Building not insured. The Dwelling Form doesn't insure this type of building, so building items aren't covered. Contents still can be.";
    case "payable_above_claimed":
      return "More than claimed. The amount payable is above what the Claimant claimed. FEMA expects a supplemental Proof of Loss.";
    default:
      return check satisfies never;
  }
}

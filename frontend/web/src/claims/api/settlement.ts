// Before any schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import {
  type DamagedItemRequest,
  ItemLocation,
  replaceSettlementSheetRequestItemsMax,
  type Settlement as SettlementAnswer,
  type SettlementFactsRequest,
} from "@capstone/api-client";

import type { FieldKey } from "./claims-api";

// What an Adjuster records about settling a Reviewed Claim. The names are the API's own:
// what is saved is what was loaded with one value changed, and the path of a refusal
// finds its field.

// One thing the flood damaged. The page makes its id, so that it has one before it is saved.
export type DamagedItem = Readonly<DamagedItemRequest>;
export type ItemField = Exclude<keyof DamagedItem, "id">;

// What the Adjuster adds to the Review. null means that nobody has said, never $0.
export type SettlementFacts = Readonly<SettlementFactsRequest>;
export type FactName = keyof SettlementFacts;

// The facts that only fill a gap of the Review, and the field each stands in for. The API
// refuses them where the Review has a value.
export const GAP_FACTS = [
  ["building_type", "building_type"],
  ["occupancy", "occupancy"],
  ["coverage_a_limit_cents", "coverage_a.amount_of_coverage"],
  ["coverage_a_deductible_cents", "coverage_a.deductible"],
  ["coverage_b_limit_cents", "coverage_b.amount_of_coverage"],
  ["coverage_b_deductible_cents", "coverage_b.deductible"],
] as const satisfies readonly (readonly [FactName, FieldKey])[];
export type GapFact = (typeof GAP_FACTS)[number][0];

// What an Adjuster can change, always saved as a whole.
export type SheetContents = {
  readonly items: readonly DamagedItem[];
  readonly facts: SettlementFacts;
};

// The revision counts the changes; 0 means that nobody has saved it yet.
export type SettlementSheet = SheetContents & { readonly revision: number };

export type SettlementWarning = Readonly<SettlementAnswer["warnings"][number]>;

export type Settlement = {
  readonly sheet: SettlementSheet;
  readonly warnings: readonly SettlementWarning[];
};

export type { ItemLocation };

export const ITEM_LOCATIONS: readonly ItemLocation[] = ItemLocation.options;
export const MOST_ITEMS = replaceSettlementSheetRequestItemsMax;

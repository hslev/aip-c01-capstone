import "@/zod-setup";
import { DamagedItemRequest, SettlementFactsRequest } from "@capstone/api-client";

import type { DamagedItem, FactName, ItemField, SettlementFacts } from "./settlement";

// Reads what somebody typed on the settlement sheet and checks it by the API's own schema,
// so that the page refuses exactly what the server would.

const CENTS_PER_DOLLAR = 100;
// Thousands may be grouped, but only in threes: 12,34 may be meant as a decimal comma.
const MONEY = /^\$?\s*(?<dollars>\d{1,3}(?:,\d{3})+|\d+)(?:\.(?<cents>\d{1,2}))?$/u;
const WHOLE_NUMBER = /^\d+$/u;

type Kind = "text" | "money" | "years";

const ITEM_KINDS: Record<ItemField, Kind> = {
  description: "text",
  location: "text",
  replacement_cost_cents: "money",
  age_years: "years",
  condition_note: "text",
};

const FACT_KINDS: Record<FactName, Kind> = {
  full_replacement_cost_cents: "money",
  below_floor_limits: "text",
  coverage_a_limit_cents: "money",
  coverage_a_deductible_cents: "money",
  coverage_b_limit_cents: "money",
  coverage_b_deductible_cents: "money",
  building_type: "text",
  occupancy: "text",
};

function readMoney(text: string): number {
  const { dollars, cents = "" } = MONEY.exec(text)?.groups ?? {};
  return dollars === undefined
    ? Number.NaN
    : Number(dollars.replaceAll(",", "")) * CENTS_PER_DOLLAR + Number(cents.padEnd(2, "0"));
}

// Nothing typed is null and nonsense is NaN: the schema says where each is allowed.
function read(kind: Kind, typed: string): string | number | null {
  const text = typed.trim();
  if (text === "") {
    return null;
  }
  switch (kind) {
    case "money":
      return readMoney(text);
    case "years":
      return WHOLE_NUMBER.test(text) ? Number(text) : Number.NaN;
    case "text":
      return text;
    default:
      return kind satisfies never;
  }
}

export type Parsed<T> = { readonly ok: true; readonly value: T } | { readonly ok: false };

export function parseItemField(field: ItemField, typed: string): Parsed<DamagedItem[ItemField]> {
  const parsed = DamagedItemRequest.shape[field].safeParse(read(ITEM_KINDS[field], typed));
  return parsed.success ? { ok: true, value: parsed.data } : { ok: false };
}

export function parseFact(fact: FactName, typed: string): Parsed<SettlementFacts[FactName]> {
  const parsed = SettlementFactsRequest.shape[fact].safeParse(read(FACT_KINDS[fact], typed));
  return parsed.success ? { ok: true, value: parsed.data } : { ok: false };
}

// An item as it stands in its form, nothing of it checked yet.
export type TypedItem = Readonly<Record<ItemField, string>>;

// In the order of the form.
export const ITEM_FIELDS = [
  "description",
  "condition_note",
  "location",
  "replacement_cost_cents",
  "age_years",
] as const satisfies readonly ItemField[];

export function parseNewItem(
  id: string,
  typed: TypedItem,
):
  | { readonly ok: true; readonly item: DamagedItem }
  | { readonly ok: false; readonly invalid: readonly ItemField[] } {
  const values = ITEM_FIELDS.map((field) => [field, read(ITEM_KINDS[field], typed[field])]);
  const parsed = DamagedItemRequest.safeParse({ id, ...Object.fromEntries(values) });
  if (parsed.success) {
    return { ok: true, item: parsed.data };
  }
  const wrong = new Set(parsed.error.issues.map(({ path }) => path[0]));
  return { ok: false, invalid: ITEM_FIELDS.filter((field) => wrong.has(field)) };
}

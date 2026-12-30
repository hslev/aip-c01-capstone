// PROTOTYPE (throwaway) for "Prototype: the damaged-items table and the recommendation
// panel" (#161). The domain as #154, #155 and #158 decided it: the "agent" only judges
// (canned below), and `calculate` does all the money, again after every edit.

export type Outcome = "covered" | "not_covered" | "undetermined";
export type Side = "A" | "B";
export type Location = "basement" | "below_elevated" | "living" | "garage" | "outside";

export type Item = {
  id: string;
  description: string;
  location: Location;
  cost: number;
  age: number | null;
  condition: string;
};

export type Facts = {
  fullCost: number | null;
  elevated: "yes" | "no" | "unknown";
  limitA: number | null;
  limitB: number | null;
  deductibleA: number | null;
  deductibleB: number | null;
  buildingType: "single_family" | "multi_family" | "condominium" | "non_residential" | null;
  occupancy: "principal_residence" | "secondary_residence" | "tenant" | null;
};

export type ItemClass = keyof typeof CLASSES;
type LimitGroup = "none" | "special";

export type Judgment = {
  outcome: Outcome;
  side: Side;
  cls: ItemClass;
  wear?: "better" | "expected" | "worse";
  group?: LimitGroup;
  reason: string;
  clauses: string[];
  missing?: string[];
  question?: string;
  // The grounding check doubts it.
  isWeak?: boolean;
};

// The Adjuster's own decision on an item. Depreciation is typed as an amount.
export type Edit = {
  outcome: Outcome;
  side: Side;
  depreciation: string;
  isSpecial: boolean;
  // The Adjuster's own reasoning, and the Policy clauses it rests on, if any.
  reason: string;
  clauses: string[];
  // The words picked out of a cited clause; a clause without any is cited as a whole.
  quotes: Record<string, string>;
};

export type Line = {
  item: Item;
  outcome: Outcome;
  side: Side;
  cls: ItemClass | null;
  depreciation: number;
  net: number;
  how: string;
  howClause: string | null;
  group: LimitGroup;
  reason: string;
  clauses: string[];
  missing: string[];
  question: string | null;
  isByRule: boolean;
  isWeak: boolean;
};

export const LOCATIONS: Record<Location, string> = {
  living: "Living area",
  basement: "Basement",
  below_elevated: "Below elevated floor",
  garage: "Detached garage",
  outside: "Outside",
};
export const OUTCOMES: Record<Outcome, string> = {
  covered: "Covered",
  not_covered: "Not Covered",
  undetermined: "Undetermined",
};
export const SIDES: Record<Side, string> = { A: "Building", B: "Contents" };
export const BUILDING_TYPES = {
  single_family: "Residential single-family dwelling",
  multi_family: "Residential multi-family building",
  condominium: "Residential condominium",
  non_residential: "Non-residential building",
};
export const OCCUPANCIES = {
  principal_residence: "Owner-occupied (principal residence)",
  secondary_residence: "Owner-occupied (secondary residence)",
  tenant: "Tenant-occupied",
};

// [name, useful life in years, always depreciated]
export const CLASSES = {
  appliance: ["Kitchen and laundry appliances", 10, true],
  carpet: ["Carpet and carpet pads", 8, true],
  outdoor: ["Outdoor equipment", 10, true],
  hvac: ["Heating, cooling and water heaters", 15, false],
  finishes: ["Cabinets, drywall, paint and trim", 20, false],
  flooring: ["Hard flooring", 25, false],
  structure: ["Structure, wiring and plumbing", 50, false],
  furniture: ["Furniture", 10, true],
  electronics: ["Electronics", 5, true],
  clothing: ["Clothing and linens", 5, true],
  household: ["Other household goods", 10, true],
  cleanup: ["Clean-up work", null, false],
} as const satisfies Record<string, readonly [string, number | null, boolean]>;

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const usd0 = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});
export function money(n: number): string {
  const text = (Number.isInteger(n) ? usd0 : usd).format(Math.abs(n));
  return n < 0 ? `−${text}` : text;
}

export type NumberKind = "cost" | "age" | "money";

// What was typed in a number field: a value to keep (null is blank), or what is wrong with it.
export function readNumber(
  text: string,
  kind: NumberKind,
): { value: number | null; problem: null } | { value: null; problem: string } {
  const plain = text.replaceAll(/[$,\s]/g, "");
  const n = /^(?:\d+\.?\d*|\.\d+)$/u.test(plain) ? Number(plain) : Number.NaN;
  if (plain === "" && kind !== "cost") return { value: null, problem: null };
  const problem = {
    cost: n > 0 && n <= 10_000_000 ? null : "Enter a cost above $0",
    age: Number.isInteger(n) && n <= 150 ? null : "Enter whole years, 0 to 150, or leave blank",
    money: n >= 0 && n <= 100_000_000 ? null : "Enter an amount, or leave blank",
  }[kind];
  return problem === null ? { value: n, problem } : { value: null, problem };
}

const NFIP_MAX_A = 250_000;

// At the maximum limit the house counts as insured to its value, whatever it costs.
export function needsFullCost(f: Facts): boolean {
  return f.limitA === null || f.limitA < NFIP_MAX_A;
}

// Whether the house is paid at replacement cost, or the facts that decide it are missing.
function settlement(f: Facts): "RC" | "ACV" | { missing: string[] } {
  if (f.buildingType === "multi_family" || f.buildingType === "non_residential") return "ACV";
  if (f.occupancy !== null && f.occupancy !== "principal_residence") return "ACV";
  const missing: string[] = [];
  if (f.buildingType === null) missing.push("Building type");
  if (f.occupancy === null) missing.push("Occupancy");
  if (f.limitA === null) missing.push("Building coverage limit");
  else if (f.limitA < NFIP_MAX_A && f.fullCost === null) missing.push("Full replacement cost");
  if (missing.length > 0) return { missing };
  return isUnderinsured(f) ? "ACV" : "RC";
}

export function isUnderinsured({ limitA, fullCost }: Facts): boolean {
  return limitA !== null && fullCost !== null && limitA < NFIP_MAX_A && limitA < 0.8 * fullCost;
}

const cents = (n: number) => Math.round(n * 100) / 100;

function judgedLine(item: Item, j: Judgment, f: Facts): Line {
  const base: Line = {
    item,
    outcome: j.outcome,
    side: j.side,
    cls: j.cls,
    depreciation: 0,
    net: 0,
    how: "",
    howClause: null,
    group: j.group ?? "none",
    reason: j.reason,
    clauses: j.clauses,
    missing: j.missing ?? [],
    question: j.question ?? null,
    isByRule: false,
    isWeak: j.isWeak ?? false,
  };
  if (
    j.side === "A" &&
    (f.buildingType === "multi_family" || f.buildingType === "non_residential")
  ) {
    return {
      ...base,
      outcome: "not_covered",
      reason: `The Dwelling Form doesn't insure a ${f.buildingType === "multi_family" ? "multi-family" : "non-residential"} building.`,
      clauses: ["I.A"],
      missing: [],
      question: null,
      isByRule: true,
      isWeak: false,
    };
  }
  if (j.outcome !== "covered") return base;
  const [name, life, isAlways] = CLASSES[j.cls];
  if (life === null) {
    return { ...base, net: item.cost, how: "Work isn't depreciated." };
  }
  const mustDepreciate = isAlways || j.side === "B" || item.location === "garage";
  if (!mustDepreciate) {
    const method = settlement(f);
    if (typeof method === "object") {
      return { ...base, outcome: "undetermined", missing: method.missing };
    }
    if (method === "RC") {
      return {
        ...base,
        net: item.cost,
        how: "Paid at replacement cost: principal residence, insured to at least 80% or the maximum.",
        howClause: "VII.R.1.a",
      };
    }
  }
  if (item.age === null) return { ...base, outcome: "undetermined", missing: ["Age"] };
  const shift = j.wear === "worse" ? 0.1 : j.wear === "better" ? -0.1 : 0;
  const rate = Math.min(0.8, Math.max(0, item.age / life + shift));
  const depreciation = cents(item.cost * rate);
  const wear = shift === 0 ? "" : `, ${shift > 0 ? "plus" : "minus"} 10 points for its condition`;
  return {
    ...base,
    depreciation,
    net: cents(item.cost - depreciation),
    how: `${name}: ${item.age} of ${life} years${wear} = ${Math.round(rate * 100)}%${rate === 0.8 ? " (the most we take off)" : ""}.`,
    howClause:
      j.side === "B"
        ? "VII.R.4.e"
        : item.location === "garage"
          ? "VII.R.4.d"
          : isAlways
            ? "VII.R.4.f"
            : "VII.R.4.a",
  };
}

export function editProblem(edit: Edit, item: Item): string | null {
  if (edit.outcome === "undetermined") return "Decide whether it is covered";
  const amount = Number(edit.depreciation.replaceAll(/[$,\s]/g, "") || Number.NaN);
  if (edit.outcome === "covered" && !(amount >= 0 && amount <= item.cost))
    return `Enter a depreciation from $0 to ${money(item.cost)}`;
  if (edit.reason.trim() === "") return "Explain your decision";
  return null;
}

function editedLine(line: Line, edit: Edit): Line {
  const problem = editProblem(edit, line.item);
  const isCovered = edit.outcome === "covered";
  const depreciation = isCovered ? Number(edit.depreciation.replaceAll(/[$,\s]/g, "") || 0) : 0;
  return {
    ...line,
    outcome:
      problem === null || problem === "Explain your decision" ? edit.outcome : "undetermined",
    side: edit.side,
    depreciation,
    net: isCovered ? cents(line.item.cost - depreciation) : 0,
    how: "Depreciation set by you.",
    howClause: null,
    group: edit.isSpecial && edit.side === "B" ? "special" : "none",
    missing: problem === null ? [] : line.missing,
    question: problem === null ? null : line.question,
    isWeak: false,
    isByRule: false,
  };
}

export type Reduction = { label: string; amount: number; clause: string };
export type CoverageTotal = {
  side: Side;
  count: number;
  cost: number;
  depreciation: number;
  reductions: Reduction[];
  payable: number | null;
  missing: string[];
  claimed: number | null;
};

const sum = (ns: number[]) => cents(ns.reduce((a, b) => a + b, 0));

function coverage(side: Side, lines: Line[], f: Facts, claimed: number | null): CoverageTotal {
  const mine = lines.filter((l) => l.outcome === "covered" && l.side === side);
  const limit = side === "A" ? f.limitA : f.limitB;
  const deductible = side === "A" ? f.deductibleA : f.deductibleB;
  const reductions: Reduction[] = [];
  let left = sum(mine.map((l) => l.net));
  const reduce = (label: string, amount: number, clause: string) => {
    const real = Math.min(cents(amount), left);
    if (real > 0) {
      reductions.push({ label, amount: real, clause });
      left = cents(left - real);
    }
  };
  if (side === "B") {
    const special = sum(mine.filter((l) => l.group === "special").map((l) => l.net));
    reduce("Special limit of $2,500", special - 2500, "III.B.8");
  } else if (limit !== null) {
    const garage = sum(mine.filter((l) => l.item.location === "garage").map((l) => l.net));
    reduce("Detached garage, at most 10% of the limit", garage - limit * 0.1, "III.A.3");
  }
  const missing = [
    ...(limit === null ? [`${SIDES[side]} coverage limit`] : []),
    ...(deductible === null ? [`${SIDES[side]} deductible`] : []),
  ];
  if (deductible !== null) reduce("Deductible", deductible, "VI.A");
  if (limit !== null) reduce("Over the coverage limit", left - limit, "VI.A");
  return {
    side,
    count: mine.length,
    cost: sum(mine.map((l) => l.item.cost)),
    depreciation: sum(mine.map((l) => l.depreciation)),
    reductions,
    payable: missing.length > 0 ? null : left,
    missing,
    claimed,
  };
}

export type Settlement = {
  agent: Line[];
  lines: Line[];
  totals: [CoverageTotal, CoverageTotal];
  payable: number | null;
  leftOut: Line[];
};

export type Claimed = { A: number | null; B: number | null };

export function calculate(
  items: Item[],
  judgments: Record<string, Judgment>,
  facts: Facts,
  edits: Record<string, Edit>,
  claimed: Claimed,
): Settlement {
  const agent = items.map((i) => judgedLine(i, judgments[i.id] ?? guess(i), facts));
  const lines = agent.map((l) => {
    const edit = edits[l.item.id];
    return edit === undefined ? l : editedLine(l, edit);
  });
  const a = coverage("A", lines, facts, claimed.A);
  const b = coverage("B", lines, facts, claimed.B);
  return {
    agent,
    lines,
    totals: [a, b],
    payable: a.payable === null || b.payable === null ? null : cents(a.payable + b.payable),
    leftOut: lines.filter((l) => l.outcome === "undetermined"),
  };
}

export const NO_JUDGMENT: Judgment = {
  outcome: "undetermined",
  side: "A",
  cls: "household",
  reason: "",
  clauses: [],
};

// ---- The sample Claim -------------------------------------------------------------------

export const FACTS: Facts = {
  fullCost: 310_000,
  elevated: "yes",
  limitA: 250_000,
  limitB: 100_000,
  deductibleA: 1250,
  deductibleB: 1250,
  buildingType: "single_family",
  occupancy: "principal_residence",
};
export const CLAIMED: Claimed = { A: 48_310.55, B: 12_480 };

const item = (
  id: string,
  description: string,
  location: Location,
  cost: number,
  age: number | null,
  condition = "",
): Item => ({ id, description, location, cost, age, condition });

export const ITEMS: Item[] = [
  item("drywall", "Drywall, lower 4 ft, living room and hall", "living", 8400, 12),
  item("cabinets", "Base kitchen cabinets, built in, 14 ft", "living", 11_200, 12),
  item("floor", "Vinyl plank flooring, 620 sq ft", "living", 6900, 4),
  item("fridge", "Refrigerator", "living", 1900, 6),
  item("washer", "Clothes washer, connected", "below_elevated", 950, null),
  item("sofa", "Sectional sofa", "living", 2800, 5, "Worn before the flood"),
  item("jewelry", "Gold watch and two rings", "living", 6400, 3),
  item("deck", "Wooden deck behind the house, 240 sq ft", "outside", 7500, 9),
  item("enclosure", "Drywall and trim in the ground-level enclosure", "below_elevated", 3100, 12),
  item("ac", "Central air conditioner, connected", "below_elevated", 5600, 7),
  item("garage", "Garage door and wiring", "garage", 4800, 10),
  item("cleanup", "Clean-up and drying, ground-level enclosure", "below_elevated", 2400, null),
];

export const JUDGMENTS: Record<string, Judgment> = {
  drywall: {
    outcome: "covered",
    side: "A",
    cls: "finishes",
    reason:
      "Interior drywall is part of the dwelling, and this is above the lowest elevated floor.",
    clauses: ["III.A.1"],
  },
  cabinets: {
    outcome: "covered",
    side: "A",
    cls: "finishes",
    reason: "Permanently installed cabinets are insured as building property.",
    clauses: ["III.A.7.o"],
  },
  floor: {
    outcome: "covered",
    side: "A",
    cls: "flooring",
    reason: "Installed hard flooring is part of the dwelling.",
    clauses: ["III.A.1"],
  },
  fridge: {
    outcome: "covered",
    side: "A",
    cls: "appliance",
    reason: "Refrigerators are insured under Coverage A only.",
    clauses: ["III.A.7.s"],
  },
  washer: {
    outcome: "covered",
    side: "B",
    cls: "appliance",
    reason:
      "A connected clothes washer is one of the few contents insured below the lowest elevated floor.",
    clauses: ["III.B.4.d", "III.B.5.b"],
  },
  sofa: {
    outcome: "covered",
    side: "B",
    cls: "furniture",
    wear: "worse",
    reason: "Household furniture inside the building is insured as personal property.",
    clauses: ["III.B.1"],
  },
  jewelry: {
    outcome: "covered",
    side: "B",
    cls: "household",
    group: "special",
    reason: "Watches and jewelry are insured as contents, within the shared special limit.",
    clauses: ["III.B.1", "III.B.8.c"],
  },
  deck: {
    outcome: "not_covered",
    side: "A",
    cls: "structure",
    reason:
      "The deck lies outside the building's perimeter walls, which the Policy doesn't insure.",
    clauses: ["IV.9"],
  },
  enclosure: {
    outcome: "not_covered",
    side: "A",
    cls: "finishes",
    isWeak: true,
    reason:
      "Below the lowest elevated floor only listed items are insured. The list has drywall for basements, not for an enclosure like this one.",
    clauses: ["III.A.8", "III.A.8.a.3"],
  },
  ac: {
    outcome: "covered",
    side: "A",
    cls: "hvac",
    reason:
      "A connected central air conditioner is on the list for areas below the elevated floor.",
    clauses: ["III.A.7.f", "III.A.8.a.1"],
  },
  garage: {
    outcome: "covered",
    side: "A",
    cls: "structure",
    reason:
      "A detached garage at the described location is insured, up to 10% of the building limit.",
    clauses: ["III.A.3"],
  },
  cleanup: {
    outcome: "covered",
    side: "A",
    cls: "cleanup",
    reason: "Clean-up below the lowest elevated floor is insured.",
    clauses: ["III.A.8.b"],
  },
};

// The stand-in for the agent on items typed into the prototype.
function guess(i: Item): Judgment {
  if (i.location === "outside")
    return {
      outcome: "undetermined",
      side: "A",
      cls: "outdoor",
      reason: "",
      clauses: ["IV.1", "IV.9"],
      question: "Is it attached to the house, or does it stand on its own?",
    };
  const isContents = /sofa|chair|table|bed|tv|cloth|lamp|desk|rug|book|dryer|computer/i.test(
    i.description,
  );
  return {
    outcome: "covered",
    side: isContents ? "B" : "A",
    cls: isContents ? "furniture" : "finishes",
    reason: isContents
      ? "Household property inside the building is insured as personal property."
      : "It is part of the dwelling.",
    clauses: [isContents ? "III.B.1" : "III.A.1"],
  };
}

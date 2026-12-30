// PROTOTYPE (throwaway): the real Policy text (FEMA F-122 / October 2021, 44 CFR part 61,
// App. A(1)), one entry per clause. policy.json came from a script over the eCFR XML.
import raw from "./policy.json";

export type Clause = {
  id: string | null;
  level: number;
  label: string;
  text: string;
  under?: string;
};
const ALL = raw as Clause[];
export const POLICY: readonly Clause[] = ALL;
export const ARTICLES = ALL.filter((c) => c.id !== null && !c.id.includes("."));
const at = (id: string) => ALL.findIndex((c) => c.id === id);

export const POLICY_EDITION = "Dwelling Form, F-122, October 2021";

export function clause(id: string): Clause | undefined {
  return ALL[at(id)];
}

// What the clause sits under, outermost first: "III. Property Insured", "A. Coverage A…".
export function trail(id: string): Clause[] {
  const parts = id.split(".");
  return parts
    .slice(0, -1)
    .map((_, i) => clause(parts.slice(0, i + 1).join(".")))
    .filter((c) => c !== undefined);
}

// The clause with everything under it.
export function passage(id: string): Clause[] {
  const start = at(id);
  if (start < 0) return [];
  const level = ALL[start]?.level ?? 0;
  const length = ALL.slice(start + 1).findIndex((c) => c.id !== null && c.level <= level);
  return ALL.slice(start, length < 0 ? undefined : start + 1 + length);
}

// By number ("iii.b.1") or by words. Headings alone support nothing, so they are left out.
export function findClauses(query: string, most = 6): Clause[] {
  const words = query.trim().toLowerCase().split(/\s+/u).filter(Boolean);
  const [first] = words;
  if (first === undefined) return [];
  const citable = ALL.filter((c) => c.id !== null && c.level > 0);
  const byNumber = citable.filter((c) => c.id?.toLowerCase().startsWith(first));
  const found =
    words.length === 1 && byNumber.length > 0
      ? byNumber
      : citable.filter((c) => words.every((w) => c.text.toLowerCase().includes(w)));
  return found.slice(0, most);
}

// "III.A" for III.A.7.o, and the whole article where it has no lettered sections.
export function sectionOf(id: string): string {
  const [article = id, section] = id.split(".");
  return section !== undefined && /^[A-Z]$/.test(section) ? `${article}.${section}` : article;
}

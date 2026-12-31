// Before the generated schemas are built: see zod-setup.ts.
import "@/zod-setup";
import { ReplaceSettlementSheetRequest } from "@capstone/api-client";

import { ApiError, type FieldProblem } from "@/shared/api";

import type { ClaimDetail, ClaimId, ClaimsApi } from "./claims-api";
import {
  GAP_FACTS,
  type SettlementFacts,
  type SettlementSheet,
  type SheetContents,
} from "./settlement";

// The API's rules for the settlement sheet (claims_handling/domain/settlement_sheet.py).

const BLANK_FACTS: SettlementFacts = {
  full_replacement_cost_cents: null,
  below_floor_limits: "unknown",
  coverage_a_limit_cents: null,
  coverage_a_deductible_cents: null,
  coverage_b_limit_cents: null,
  coverage_b_deductible_cents: null,
  building_type: null,
  occupancy: null,
};
const UNSAVED: SettlementSheet = { revision: 0, items: [], facts: BLANK_FACTS };

function problemsOf(
  { reviewed }: ClaimDetail,
  { items, facts }: SheetContents,
): readonly FieldProblem[] {
  const known = new Set(reviewed.flatMap(({ field, value }) => (value === null ? [] : [field])));
  const ids = items.map(({ id }) => id);
  return [
    ...ids.flatMap((id, index) =>
      ids.indexOf(id) < index ? [{ path: `/items/${index}/id`, code: "duplicate" }] : [],
    ),
    ...GAP_FACTS.filter(([fact, field]) => facts[fact] !== null && known.has(field)).map(
      ([fact]) => ({
        path: `/facts/${fact}`,
        code: "already_reviewed",
      }),
    ),
  ];
}

function isSame(a: SheetContents, b: SheetContents): boolean {
  // Both come out of the same schema, so their keys are in the same order.
  return JSON.stringify([a.items, a.facts]) === JSON.stringify([b.items, b.facts]);
}

function refuse(errors: readonly FieldProblem[]): never {
  throw new ApiError({ kind: "InvalidInput", errors });
}

// `find` rejects a Claim the caller can't see.
export function createFakeSettlements(
  find: (id: ClaimId) => ClaimDetail,
): Pick<ClaimsApi, "getSettlement" | "replaceSettlementSheet"> {
  const sheets = new Map<ClaimId, SettlementSheet>();
  return {
    getSettlement: async (id) =>
      Promise.resolve({ sheet: sheets.get(find(id).id) ?? UNSAVED, warnings: [] }),
    replaceSettlementSheet: async (id, sheet) => {
      const parsed = ReplaceSettlementSheetRequest.safeParse(sheet);
      if (!parsed.success) {
        return refuse(
          parsed.error.issues.map(({ path, code }) => ({ path: `/${path.join("/")}`, code })),
        );
      }
      const claim = find(id);
      if (claim.state !== "reviewed") {
        throw new ApiError({ kind: "Conflict" });
      }
      const { revision, items, facts } = parsed.data;
      const problems = problemsOf(claim, { items, facts });
      if (problems.length > 0) {
        return refuse(problems);
      }
      const stored = sheets.get(id) ?? UNSAVED;
      if (isSame(stored, { items, facts })) {
        return Promise.resolve({ sheet: stored, warnings: [] });
      }
      if (stored.revision !== revision) {
        throw new ApiError({ kind: "Conflict" });
      }
      const saved = { revision: revision + 1, items, facts };
      sheets.set(id, saved);
      return Promise.resolve({ sheet: saved, warnings: [] });
    },
  };
}

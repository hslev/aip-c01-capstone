import { expect, test } from "bun:test";

import {
  claimId,
  type ClaimsApi,
  createFakeClaimsApi,
  type FakeClaim,
  type ReviewSubmission,
  type Settlement,
} from "@/claims";
import { failureOf } from "@/shared/api";
import { type Caller, callerId, type StaffRole } from "@/shared/auth";

const PROOF_OF_LOSS = new File(["%PDF-1.7"], "proof-of-loss.pdf");
const DETAILS = { policyNumber: "FL12345678", dateOfLoss: "2026-04-30", region: "FL" } as const;
const REVIEW: ReviewSubmission = {
  uploadId: null,
  decisions: {},
  isDuplicateAcknowledged: false,
};

const ITEM = {
  id: "0197a3b0-0000-7000-8000-00000000000a",
  description: "Drywall, 620 sq ft",
  location: "basement",
  replacement_cost_cents: 186_000,
  age_years: null,
  condition_note: null,
} as const;
const BLANK_FACTS = {
  full_replacement_cost_cents: null,
  below_floor_limits: "unknown",
  coverage_a_limit_cents: null,
  coverage_a_deductible_cents: null,
  coverage_b_limit_cents: null,
  coverage_b_deductible_cents: null,
  building_type: null,
  occupancy: null,
} as const;
const CONTENTS = { items: [ITEM], facts: BLANK_FACTS };

function caller(role: StaffRole | null, id = "ada"): Caller {
  return { id: callerId(id), displayName: "Ada", role, region: "FL" };
}

function claimOf(owner: string, id: string): FakeClaim {
  return {
    id,
    owner: callerId(owner),
    claimNumber: `CLM-2026-${id}`,
    state: "awaiting_review",
    policyholderName: "Pat Holder",
  };
}

async function outcomeOf(call: () => Promise<unknown>): Promise<string> {
  try {
    await call();
    return "answered";
  } catch (error) {
    return failureOf(error).kind;
  }
}

// Everything the api can be asked about one Claim.
function callsAbout(api: ClaimsApi, id: string): (() => Promise<unknown>)[] {
  return [
    async () => api.attachDocument(claimId(id), "key"),
    async () => api.getClaim(claimId(id)),
    async () => api.getDocument(claimId(id)),
    async () => api.submitReview(claimId(id), REVIEW),
    async () => api.getSettlement(claimId(id)),
    async () => api.replaceSettlementSheet(claimId(id), { ...CONTENTS, revision: 0 }),
  ];
}

// A document that is read is what live updates tell about.
async function newsAfterUpload(api: ClaimsApi): Promise<number> {
  let news = 0;
  const stop = api.onClaimsChanged(() => {
    news += 1;
  });
  await outcomeOf(async () => {
    const { grant } = await api.openClaimByUpload("key");
    await api.uploadDocument(grant, PROOF_OF_LOSS, () => {});
  });
  await Bun.sleep(20);
  stop();
  return news;
}

// The refusal comes first: a role that has no Claims must not learn which ones exist.
test.each(["claims-supervisor", "analyst", "admin", null] as const)(
  "a caller with the role %p is refused on every call and hears no live updates",
  async (role) => {
    const api = createFakeClaimsApi({
      claims: [claimOf("ada", "1")],
      caller: caller(role),
      readMs: 1,
    });
    const { grant } = await createFakeClaimsApi().openClaimByUpload("key");

    const outcomes = await Promise.all(
      [
        async () => api.listClaims(null),
        async () => api.openClaimByForm(DETAILS, "key"),
        async () => api.openClaimByUpload("key"),
        async () => api.uploadDocument(grant, PROOF_OF_LOSS, () => {}),
        ...callsAbout(api, "1"),
        ...callsAbout(api, "unknown"),
      ].map(outcomeOf),
    );

    expect(new Set(outcomes)).toEqual(new Set(["Forbidden"]));
    expect(await newsAfterUpload(api)).toBe(0);
  },
);

// Refusals must not hide the other half: an Adjuster hears about their own document.
test("an Adjuster hears live updates", async () => {
  const api = createFakeClaimsApi({ caller: caller("adjuster"), readMs: 1 });

  // Once as the connection opens, once as the document has been read.
  expect(await newsAfterUpload(api)).toBe(2);
});

// Nobody may learn that another Adjuster's Claim exists, so it can't differ from an unknown one.
test("another Adjuster's Claim is not listed and can't be told from an unknown one", async () => {
  const api = createFakeClaimsApi({
    claims: [claimOf("bob", "2"), claimOf("ada", "1")],
    caller: caller("adjuster"),
  });

  const { claims } = await api.listClaims(null);
  expect(claims.map(({ claimNumber }) => claimNumber)).toEqual(["CLM-2026-1"]);
  const outcomes = await Promise.all(
    [...callsAbout(api, "2"), ...callsAbout(api, "unknown")].map(outcomeOf),
  );
  expect(new Set(outcomes)).toEqual(new Set(["NotFound"]));
  expect((await api.getClaim(claimId("1"))).claimNumber).toBe("CLM-2026-1");
});

// Pages are cut from the caller's own Claims, or a page could come out short or empty.
test("another Adjuster's Claims take no place on a page", async () => {
  const api = createFakeClaimsApi({
    claims: [claimOf("bob", "3"), claimOf("ada", "2"), claimOf("ada", "1")],
    caller: caller("adjuster"),
    pageSize: 1,
  });

  const first = await api.listClaims(null);
  const second = await api.listClaims(first.nextCursor);

  expect([...first.claims, ...second.claims].map(({ id }) => String(id))).toEqual(["2", "1"]);
  expect(second.nextCursor).toBeNull();
});

// Whoever opens a Claim works on it.
test("a Claim that an Adjuster opens is theirs", async () => {
  const api = createFakeClaimsApi({ claims: [claimOf("bob", "1")], caller: caller("adjuster") });

  const byForm = await api.openClaimByForm(DETAILS, "form");
  const { claim: byUpload } = await api.openClaimByUpload("upload");

  const { claims } = await api.listClaims(null);
  expect(claims.map(({ id }) => id)).toEqual([byUpload.id, byForm.id]);
  expect((await api.getClaim(byForm.id)).claimNumber).toBe(byForm.claimNumber);
});

// Component tests pass no caller, and must go on seeing every Claim they set up.
test("without a caller nothing is checked", async () => {
  const api = createFakeClaimsApi({ claims: [claimOf("bob", "2"), claimOf("ada", "1")] });

  expect((await api.listClaims(null)).claims).toHaveLength(2);
  expect((await api.getClaim(claimId("2"))).claimNumber).toBe("CLM-2026-2");
});

type Item = Settlement["sheet"]["items"][number];
type Facts = Settlement["sheet"]["facts"];

const REVIEWED: FakeClaim = { ...claimOf("ada", "1"), state: "reviewed" };

async function refusalOf(call: Promise<unknown>) {
  try {
    await call;
    return null;
  } catch (error) {
    return failureOf(error);
  }
}

// The fake has to answer as the API does, or the page would be tested against another one
// (backend: claims_handling/domain/settlement_sheet.py).
test("a sheet starts empty and is replaced as a whole", async () => {
  const api = createFakeClaimsApi({ claims: [REVIEWED] });
  const id = claimId("1");

  expect((await api.getSettlement(id)).sheet).toEqual({
    revision: 0,
    items: [],
    facts: BLANK_FACTS,
  });

  const saved = await api.replaceSettlementSheet(id, { ...CONTENTS, revision: 0 });

  expect(saved.sheet).toEqual({ ...CONTENTS, revision: 1 });
  expect(await api.getSettlement(id)).toEqual(saved);
});

// The second try after a lost answer still carries the old revision.
test("an old revision is a Conflict, unless it sends exactly what is stored", async () => {
  const api = createFakeClaimsApi({ claims: [REVIEWED] });
  const id = claimId("1");
  await api.replaceSettlementSheet(id, { ...CONTENTS, revision: 0 });

  const again = await api.replaceSettlementSheet(id, { ...CONTENTS, revision: 0 });
  const other = await refusalOf(
    api.replaceSettlementSheet(id, { ...CONTENTS, items: [], revision: 0 }),
  );

  expect(again.sheet.revision).toBe(1);
  expect(other).toEqual({ kind: "Conflict" });
});

test.each(["awaiting_review", "settlement_proposed"] as const)(
  "the sheet of a Claim that is %p can't be changed",
  async (state) => {
    const api = createFakeClaimsApi({ claims: [{ ...REVIEWED, state }] });

    const refusal = await refusalOf(
      api.replaceSettlementSheet(claimId("1"), { ...CONTENTS, revision: 0 }),
    );

    expect(refusal).toEqual({ kind: "Conflict" });
  },
);

test("values the API refuses are named by their place in the request", async () => {
  const reviewed = [
    { field: "building_type", decision: "accept", value: "single_family" },
    { field: "occupancy", decision: "correct", value: null },
  ] as const;
  const api = createFakeClaimsApi({ claims: [{ ...REVIEWED, reviewed }] });
  const replace = async ({
    items = [],
    facts,
  }: {
    items?: readonly Item[];
    facts?: Partial<Facts>;
  }) => {
    const refusal = await refusalOf(
      api.replaceSettlementSheet(claimId("1"), {
        revision: 0,
        items,
        facts: { ...BLANK_FACTS, ...facts },
      }),
    );
    return refusal?.kind === "InvalidInput" ? refusal.errors.map(({ path }) => path) : refusal;
  };

  expect(await replace({ items: [{ ...ITEM, replacement_cost_cents: 0 }] })).toEqual([
    "/items/0/replacement_cost_cents",
  ]);
  expect(await replace({ items: [ITEM, ITEM] })).toEqual(["/items/1/id"]);
  expect(await replace({ facts: { building_type: "condominium" } })).toEqual([
    "/facts/building_type",
  ]);
  expect(await replace({ facts: { occupancy: "tenant_occupied" } })).toBeNull();
});

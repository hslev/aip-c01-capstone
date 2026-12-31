import { expect, test } from "bun:test";

import {
  claimId,
  type ClaimsApi,
  createFakeClaimsApi,
  createHttpClaimsApi,
  uploadId,
} from "@/claims";

const DETAILS = { policyNumber: "FL12345678", dateOfLoss: "2026-04-30", region: "FL" } as const;
const SUMMARY = {
  claim_id: "0197a3b0-0000-7000-8000-000000000001",
  claim_number: "CLM-2026-000001",
  state: "opened",
  opened_by: "form",
  opened_at: "2026-05-01T09:00:00Z",
  policyholder_name: null,
  likely_duplicate: null,
};
const CLAIM = {
  id: claimId(SUMMARY.claim_id),
  claimNumber: "CLM-2026-000001",
  state: "opened",
  policyholderName: null,
  likelyDuplicate: null,
} as const;

const UPLOAD_ID = "0197a3b0-0000-7000-8000-000000000002";

const FILE = new File(["%PDF-"], "claim.pdf", { type: "application/pdf" });

function apiAnswering(body: unknown, status = 200) {
  const requests: Request[] = [];
  const api: ClaimsApi = createHttpClaimsApi({
    baseUrl: "https://site.example/api",
    liveUrl: "wss://site.example/ws",
    idToken: () => Promise.resolve("token-1"),
    fetchFn: (request) => {
      requests.push(request);
      return Promise.resolve(Response.json(body, { status }));
    },
  });
  return { api, requests };
}

// The names on the wire are the contract's; the key is what makes a retry safe.
test("opening a Claim by form sends its details under the idempotency key", async () => {
  const { api, requests } = apiAnswering(SUMMARY, 201);

  expect(await api.openClaimByForm(DETAILS, "a-key-of-16-chars")).toEqual(CLAIM);

  const [request] = requests;
  expect(request?.method).toBe("POST");
  expect(request?.url).toBe("https://site.example/api/claims");
  expect(request?.headers.get("idempotency-key")).toBe("a-key-of-16-chars");
  expect(await request?.json()).toEqual({
    opened_by: "form",
    policy_number: "FL12345678",
    date_of_loss: "2026-04-30",
    region: "FL",
  });
});

// A cursor is opaque, so it may hold characters a URL gives a meaning to.
test("a page of My Claims is asked for by its cursor", async () => {
  const { api, requests } = apiAnswering({ claims: [SUMMARY], next_cursor: "next" });

  expect(await api.listClaims(null)).toEqual({ claims: [CLAIM], nextCursor: "next" });
  await api.listClaims("a+b=");

  expect(requests.map((r) => r.url)).toEqual([
    "https://site.example/api/claims",
    "https://site.example/api/claims?cursor=a%2Bb%3D",
  ]);
});

const GRANT = {
  uploadId: uploadId(UPLOAD_ID),
  url: "https://bucket.example/",
  fields: { key: "claims/1/2", policy: "p" },
};
const OPENED = {
  ...SUMMARY,
  opened_by: "upload",
  upload: {
    upload_id: UPLOAD_ID,
    url: "https://bucket.example/",
    fields: { key: "claims/1/2", policy: "p" },
    expires_at: "2026-05-01T09:15:00Z",
  },
};

// The API opens the Claim and lets the browser send the file past it, in one answer.
test("opening a Claim by upload answers with the Claim and its grant", async () => {
  const { api, requests } = apiAnswering(OPENED, 201);

  expect(await api.openClaimByUpload("a-key-of-16-chars")).toEqual({
    claim: CLAIM,
    grant: GRANT,
  });

  expect(requests[0]?.headers.get("idempotency-key")).toBe("a-key-of-16-chars");
  expect(await requests[0]?.json()).toEqual({ opened_by: "upload" });
});

// Attaching has no details of its own: the Claim is in the address.
test("attaching a document asks for a grant under the idempotency key", async () => {
  const { api, requests } = apiAnswering(OPENED.upload, 201);

  expect(await api.attachDocument(CLAIM.id, "a-key-of-16-chars")).toEqual(GRANT);

  const [request] = requests;
  expect(request?.method).toBe("POST");
  expect(request?.url).toBe(`https://site.example/api/claims/${SUMMARY.claim_id}/proof-of-loss`);
  expect(request?.headers.get("idempotency-key")).toBe("a-key-of-16-chars");
});

// Storage answers in XML, so each status has to lead to the right advice: wait,
// choose another file, or try again under a new grant.
test.each([
  [503, "Unavailable"],
  [400, "InvalidInput"],
  [403, "UpstreamFailed"],
] as const)("storage refusing a document with %i is %s", async (status, kind) => {
  const api = createHttpClaimsApi({
    baseUrl: "https://site.example/api",
    liveUrl: "wss://site.example/ws",
    idToken: () => Promise.resolve("token-1"),
    postFormFn: () => Promise.resolve(status),
  });

  const uploading = api.uploadDocument(GRANT, FILE, () => {});

  expect(await uploading.catch((error: unknown) => error)).toHaveProperty("failure.kind", kind);
});

const BOX = { page: 2, left: 0.1, top: 0.2, width: 0.3, height: 0.01 } as const;
const PHONE = { field: "phone", origin: "extraction", raw: null, normalised: null } as const;
const LINK = "https://bucket.example/claims/1/2?signature=s";
const DETAIL = {
  ...SUMMARY,
  state: "awaiting_review",
  opened_by: "upload",
  fields: [{ ...PHONE, confidence: 0.31, boxes: [BOX] }],
  reviewed: [{ field: "phone", decision: "correct", value: "2395550101" }],
  required_fields: ["policy_number"],
  warnings: [{ check: "net_amount_mismatch", fields: ["net_amount_claimed"] }],
  extraction_failure: "too_many_pages",
  redaction_failed: true,
  document: { url: LINK, expires_at: "2026-05-01T09:15:00Z" },
  upload_id: UPLOAD_ID,
  likely_duplicate: { claim_number: "CLM-2026-000003", opener: "Robin Reyes" },
};

// The page's own names stay clear of the wire's, and a field keeps its blanks. The
// link stays inside: it opens the document to whoever holds it, and soon runs out.
test("a Claim's detail comes with everything its Review needs", async () => {
  const { api, requests } = apiAnswering(DETAIL);

  const claim = await api.getClaim(CLAIM.id);

  expect(claim).toEqual({
    ...CLAIM,
    state: "awaiting_review",
    uploadId: uploadId(UPLOAD_ID),
    fields: [{ ...PHONE, confidence: 0.31, boxes: [BOX] }],
    reviewed: [{ field: "phone", decision: "correct", value: "2395550101" }],
    requiredFields: ["policy_number"],
    warnings: [{ check: "net_amount_mismatch", fields: ["net_amount_claimed"] }],
    extractionFailure: "too_many_pages",
    hasRedactionFailed: true,
    hasDocument: true,
    likelyDuplicate: { claimNumber: "CLM-2026-000003", opener: "Robin Reyes" },
  });
  expect(JSON.stringify(claim)).not.toContain("signature=");
  expect(requests[0]?.url).toBe(`https://site.example/api/claims/${SUMMARY.claim_id}`);
});

test("a Review is sent as one decision per field", async () => {
  const { api, requests } = apiAnswering({ ...SUMMARY, state: "reviewed" });

  const reviewed = await api.submitReview(CLAIM.id, {
    uploadId: uploadId(UPLOAD_ID),
    decisions: {
      policy_number: { decision: "accept" },
      "coverage_b.amount_claimed": { decision: "correct", value: "12,480.00" },
    },
    isDuplicateAcknowledged: true,
  });

  expect(reviewed.state).toBe("reviewed");
  expect(requests[0]?.method).toBe("POST");
  expect(requests[0]?.url).toBe(`https://site.example/api/claims/${SUMMARY.claim_id}/review`);
  expect(await requests[0]?.json()).toEqual({
    fields: {
      policy_number: { decision: "accept" },
      "coverage_b.amount_claimed": { decision: "correct", value: "12,480.00" },
    },
    upload_id: UPLOAD_ID,
    duplicate_acknowledged: true,
  });
});

function apiWithStorage(document: () => Promise<Response>) {
  const toStorage: Request[] = [];
  const opened: ArrayBuffer[] = [];
  const api = createHttpClaimsApi({
    baseUrl: "https://site.example/api",
    liveUrl: "wss://site.example/ws",
    idToken: () => Promise.resolve("token-1"),
    fetchFn: (request) => {
      if (request.url.startsWith("https://site.example/")) {
        return Promise.resolve(Response.json(DETAIL));
      }
      toStorage.push(request);
      return document();
    },
    openPdfFn: (bytes) => {
      opened.push(bytes);
      return Promise.resolve({ pageCount: 3, draw: () => Promise.resolve() });
    },
  });
  return { api, toStorage, opened };
}

// The link carries its own permission. The user's token belongs to the API only.
test("the document is read from storage by a fresh link, without the user's token", async () => {
  const { api, toStorage, opened } = apiWithStorage(() => Promise.resolve(new Response("%PDF-")));

  const document = await api.getDocument(CLAIM.id);

  expect(document.pageCount).toBe(3);
  expect(toStorage.map((r) => r.url)).toEqual([LINK]);
  expect(toStorage[0]?.headers.get("authorization")).toBeNull();
  expect(new TextDecoder().decode(opened[0])).toBe("%PDF-");
});

test.each([
  ["storage is away", () => Promise.reject(new TypeError("Failed to fetch")), "Unavailable"],
  ["it answers 503", () => Promise.resolve(new Response("", { status: 503 })), "Unavailable"],
  ["the link ran out", () => Promise.resolve(new Response("", { status: 403 })), "UpstreamFailed"],
] as const)("a document that can't be had because %s", async (_why, answer, kind) => {
  const { api } = apiWithStorage(answer);

  const reading = api.getDocument(CLAIM.id);

  expect(await reading.catch((error: unknown) => error)).toHaveProperty("failure.kind", kind);
});

// The fake stands in for the API in tests and demo mode, so it must keep the
// promises the screens rely on.
test("the fake opens one Claim per key and lists the newest first, in pages", async () => {
  const api = createFakeClaimsApi({ pageSize: 2 });

  const first = await api.openClaimByForm(DETAILS, "key-1");
  const again = await api.openClaimByForm(DETAILS, "key-1");
  const second = await api.openClaimByForm(DETAILS, "key-2");
  const third = await api.openClaimByForm(DETAILS, "key-3");

  expect(again).toEqual(first);
  const page = await api.listClaims(null);
  expect(page.claims).toEqual([third, second]);
  expect(await api.listClaims(page.nextCursor)).toEqual({ claims: [first], nextCursor: null });
});

// The page may start to listen just after a document has been read. Without this it would
// show the Claim as Extracting for good.
test("the fake tells whoever starts to listen to look again, as a new connection does", async () => {
  const api = createFakeClaimsApi();

  const news = await new Promise<string>((resolve) => {
    api.onClaimsChanged(() => {
      resolve("look again");
    });
  });

  expect(news).toBe("look again");
});

// The screens learn from the fake what the API refuses, so it must refuse the same.
test("the fake takes a complete Review once, and names each field that isn't", async () => {
  const api = createFakeClaimsApi();
  const { claim, grant } = await api.openClaimByUpload("key-1");
  await api.uploadDocument(grant, FILE, () => {});
  const { fields } = await new Promise<Awaited<ReturnType<ClaimsApi["getClaim"]>>>((resolve) => {
    api.onClaimsChanged(() => {
      void api.getClaim(claim.id).then((news) => {
        if (news.state === "awaiting_review") {
          resolve(news);
        }
      });
    });
  });
  const decisions = Object.fromEntries(
    fields.map(({ field }) => [field, { decision: "accept" } as const]),
  );

  const complete = { uploadId: grant.uploadId, decisions, isDuplicateAcknowledged: false };
  const refused = await api
    .submitReview(claim.id, {
      ...complete,
      decisions: {
        ...decisions,
        phone: undefined,
        policy_number: { decision: "correct", value: " " },
        date_of_loss: { decision: "correct", value: "last week" },
      },
    })
    .catch((error: unknown) => error);

  expect(refused).toHaveProperty("failure", {
    kind: "InvalidInput",
    errors: [
      { path: "/fields/policy_number", code: "required" },
      { path: "/fields/phone", code: "undecided" },
      { path: "/fields/date_of_loss", code: "unparsable" },
    ],
  });
  expect((await api.submitReview(claim.id, complete)).state).toBe("reviewed");
  const again = await api.submitReview(claim.id, complete).catch((error: unknown) => error);
  expect(again).toHaveProperty("failure.kind", "Conflict");
});

const ITEM = {
  id: "0197a3b0-0000-7000-8000-00000000000a",
  description: "Drywall, 620 sq ft",
  location: "basement",
  replacement_cost_cents: 186_000,
  age_years: null,
  condition_note: null,
} as const;
const FACTS = {
  full_replacement_cost_cents: null,
  below_floor_limits: "unknown",
  coverage_a_limit_cents: null,
  coverage_a_deductible_cents: null,
  coverage_b_limit_cents: null,
  coverage_b_deductible_cents: null,
  building_type: null,
  occupancy: null,
} as const;
const SETTLEMENT = {
  sheet: { revision: 3, items: [ITEM], facts: FACTS },
  // Every one of them: slice 9b sends them, and an unknown one would refuse the whole answer.
  warnings: [
    { check: "loss_avoidance_only" },
    { check: "condominium_as_one_unit" },
    { check: "underinsured" },
    { check: "building_not_insured" },
    { check: "payable_above_claimed" },
  ],
} as const;

test("the settlement of a Claim is asked for by its id", async () => {
  const { api, requests } = apiAnswering(SETTLEMENT);

  expect(await api.getSettlement(CLAIM.id)).toEqual(SETTLEMENT);

  expect(requests[0]?.method).toBe("GET");
  expect(requests[0]?.url).toBe(`https://site.example/api/claims/${CLAIM.id}/settlement`);
});

// The whole sheet goes with the revision last seen, which is how a stale tab is noticed.
test("saving a sheet sends all of it with the revision last seen", async () => {
  const { api, requests } = apiAnswering(SETTLEMENT);
  const sheet = { revision: 2, items: [ITEM], facts: FACTS };

  expect(await api.replaceSettlementSheet(CLAIM.id, sheet)).toEqual(SETTLEMENT);

  expect(requests[0]?.method).toBe("PUT");
  expect(requests[0]?.url).toBe(`https://site.example/api/claims/${CLAIM.id}/settlement/sheet`);
  expect(await requests[0]?.json()).toEqual(sheet);
});

// Slice 10 sends this state. A page that didn't know it couldn't show My Claims at all.
test("a Claim in the state settlement_proposed can be listed", async () => {
  const { api } = apiAnswering({
    claims: [{ ...SUMMARY, state: "settlement_proposed" }],
    next_cursor: null,
  });

  expect((await api.listClaims(null)).claims[0]?.state).toBe("settlement_proposed");
});

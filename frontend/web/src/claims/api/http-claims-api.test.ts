import { expect, test } from "bun:test";

import { claimId, type ClaimsApi, createFakeClaimsApi, createHttpClaimsApi } from "@/claims";

const DETAILS = { policyNumber: "FL12345678", dateOfLoss: "2026-04-30", region: "FL" } as const;
const SUMMARY = {
  claim_id: "0197a3b0-0000-7000-8000-000000000001",
  claim_number: "CLM-2026-000001",
  state: "opened",
  opened_by: "form",
  opened_at: "2026-05-01T09:00:00Z",
  policyholder_name: null,
};
const CLAIM = {
  id: claimId(SUMMARY.claim_id),
  claimNumber: "CLM-2026-000001",
  state: "opened",
  policyholderName: null,
} as const;

const FILE = new File(["%PDF-"], "claim.pdf", { type: "application/pdf" });

function apiAnswering(body: unknown, status = 200) {
  const requests: Request[] = [];
  const api: ClaimsApi = createHttpClaimsApi({
    baseUrl: "https://site.example/api",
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

const OPENED = {
  ...SUMMARY,
  opened_by: "upload",
  upload: {
    upload_id: "0197a3b0-0000-7000-8000-000000000002",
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
    grant: { url: "https://bucket.example/", fields: { key: "claims/1/2", policy: "p" } },
  });

  expect(requests[0]?.headers.get("idempotency-key")).toBe("a-key-of-16-chars");
  expect(await requests[0]?.json()).toEqual({ opened_by: "upload" });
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
    idToken: () => Promise.resolve("token-1"),
    postFormFn: () => Promise.resolve(status),
  });

  const uploading = api.uploadDocument({ url: "https://b.example/", fields: {} }, FILE, () => {});

  expect(await uploading.catch((error: unknown) => error)).toHaveProperty("failure.kind", kind);
});

// The page's own names stay clear of the wire's, and a field keeps its blanks.
test("a Claim's detail comes with its fields", async () => {
  const field = { field: "phone", origin: "extraction", raw: null, normalised: null } as const;
  const { api, requests } = apiAnswering({
    ...SUMMARY,
    state: "awaiting_review",
    opened_by: "upload",
    fields: [{ ...field, confidence: 0.31, boxes: [] }],
  });

  expect(await api.getClaim(CLAIM.id)).toEqual({
    ...CLAIM,
    state: "awaiting_review",
    openedBy: "upload",
    fields: [{ ...field, confidence: 0.31 }],
  });
  expect(requests[0]?.url).toBe(`https://site.example/api/claims/${SUMMARY.claim_id}`);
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

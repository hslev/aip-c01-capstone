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

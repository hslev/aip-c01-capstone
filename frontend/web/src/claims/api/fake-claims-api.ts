import { claimId, type ClaimsApi, type ClaimSummary } from "./claims-api";

const DEFAULT_PAGE_SIZE = 50;

// In-memory claims api for component tests, the faked Playwright journeys and
// demo mode (#33): fakes instead of request interception, so no MSW. `claims`
// are the Claims already there, newest first.
export function createFakeClaimsApi({
  claims = [],
  pageSize = DEFAULT_PAGE_SIZE,
}: {
  claims?: readonly (Omit<ClaimSummary, "id"> & { id: string })[];
  pageSize?: number;
} = {}): ClaimsApi {
  let all: readonly ClaimSummary[] = claims.map((c) => ({ ...c, id: claimId(c.id) }));
  const openedByKey = new Map<string, ClaimSummary>();
  return {
    listClaims: (cursor) => {
      const start = cursor === null ? 0 : all.findIndex((c) => c.id === cursor) + 1;
      const page = all.slice(start, start + pageSize);
      const hasMore = start + pageSize < all.length;
      return Promise.resolve({
        claims: page,
        nextCursor: hasMore ? (page.at(-1)?.id ?? null) : null,
      });
    },
    openClaimByForm: (_details, idempotencyKey) => {
      const earlier = openedByKey.get(idempotencyKey);
      if (earlier !== undefined) {
        return Promise.resolve(earlier);
      }
      const sequence = String(all.length + 1).padStart(6, "0");
      const opened: ClaimSummary = {
        id: claimId(crypto.randomUUID()),
        claimNumber: `CLM-${new Date().getUTCFullYear()}-${sequence}`,
        state: "opened",
        policyholderName: null,
      };
      openedByKey.set(idempotencyKey, opened);
      all = [opened, ...all];
      return Promise.resolve(opened);
    },
  };
}

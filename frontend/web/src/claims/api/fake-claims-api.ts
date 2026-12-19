import { type ClaimsApi, claimId } from "./claims-api";

// In-memory claims api for component tests, the faked Playwright journeys and
// demo mode (#33): fakes instead of request interception, so no MSW.
export function createFakeClaimsApi({
  claims = [],
}: { claims?: readonly { id: string; summary: string }[] } = {}): ClaimsApi {
  const summaries = claims.map(({ id, summary }) => ({ id: claimId(id), summary }));
  return {
    listClaims: () => Promise.resolve(summaries),
  };
}

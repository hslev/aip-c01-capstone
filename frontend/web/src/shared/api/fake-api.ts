import type { Api, ClaimSummary } from "./api";

// In-memory api for component tests, the faked Playwright journeys and demo
// mode (#33): fakes instead of request interception, so no MSW.
export function createFakeApi({ claims = [] }: { claims?: readonly ClaimSummary[] } = {}): Api {
  return {
    listClaims: () => Promise.resolve(claims),
  };
}

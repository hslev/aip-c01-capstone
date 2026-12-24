import type { Page, Request } from "@playwright/test";

// The Claims Handling API at the network edge, for journeys that run the real
// HTTP code. Its answers follow the API's OpenAPI document, whose generated
// schemas the page checks them with. The backend's own tests cover its rules.

export type FakeClaimsServer = { readonly requests: Request[] };

const ALLOW_PAGE = { "access-control-allow-origin": "*", "cache-control": "no-store" };

// Call it before the page asks for My Claims.
export async function serveFakeClaims(
  page: Page,
  { isForbidden = false }: { isForbidden?: boolean } = {},
): Promise<FakeClaimsServer> {
  const seen: FakeClaimsServer = { requests: [] };
  const claims: object[] = [];

  await page.route("**/api/claims", (route) => {
    const request = route.request();
    seen.requests.push(request);
    if (isForbidden) {
      return route.fulfill({
        status: 403,
        headers: ALLOW_PAGE,
        contentType: "application/problem+json",
        body: JSON.stringify({
          type: "Forbidden",
          title: "Forbidden",
          status: 403,
          detail: "Your role doesn't allow this.",
          errors: [],
        }),
      });
    }
    if (request.method() !== "POST") {
      return route.fulfill({ headers: ALLOW_PAGE, json: { claims, next_cursor: null } });
    }
    const opened = {
      claim_id: "0197a3b0-0000-7000-8000-000000000001",
      claim_number: "CLM-2026-000001",
      state: "opened",
      opened_by: "form",
      opened_at: "2026-05-01T09:00:00Z",
      policyholder_name: null,
    };
    claims.unshift(opened);
    return route.fulfill({ status: 201, headers: ALLOW_PAGE, json: opened });
  });
  return seen;
}

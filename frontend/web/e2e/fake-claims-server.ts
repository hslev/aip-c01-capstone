import type { Page, Request } from "@playwright/test";

// The Claims Handling API at the network edge, for journeys that run the real
// HTTP code. Its answers follow the API's OpenAPI document, whose generated
// schemas the page checks them with. The backend's own tests cover its rules.

export type FakeClaimsServer = {
  readonly requests: Request[];
  // The multipart bodies that reached the bucket.
  readonly uploads: string[];
};

const CLAIM_ID = "0197a3b0-0000-7000-8000-000000000001";
// vite.config.ts allows this origin in the CSP, as the web stack does the bucket's.
const BUCKET_URL = "https://intake.invalid/";

const ALLOW_PAGE = { "access-control-allow-origin": "*", "cache-control": "no-store" };

const UPLOAD_GRANT = {
  upload_id: "0197a3b0-0000-7000-8000-000000000002",
  url: BUCKET_URL,
  fields: { key: `claims/${CLAIM_ID}/upload`, policy: "signed" },
  expires_at: "2026-05-01T09:15:00Z",
};

const EXTRACTED_CLAIM = {
  claim_id: CLAIM_ID,
  claim_number: "CLM-2026-000001",
  state: "awaiting_review",
  opened_by: "upload",
  opened_at: "2026-05-01T09:00:00Z",
  policyholder_name: "Pat Holder",
  fields: [
    {
      field: "policyholder_name",
      origin: "extraction",
      raw: "Pat Holder",
      normalised: "Pat Holder",
      confidence: 0.97,
      boxes: [],
    },
  ],
};

// The bucket, and the Claim as it is once its document has been read.
async function serveUploads(page: Page, seen: FakeClaimsServer): Promise<void> {
  await page.route(BUCKET_URL, (route) => {
    seen.uploads.push(route.request().postData() ?? "");
    return route.fulfill({ status: 204, headers: ALLOW_PAGE });
  });
  await page.route(`**/api/claims/${CLAIM_ID}`, (route) => {
    seen.requests.push(route.request());
    return route.fulfill({
      headers: ALLOW_PAGE,
      json: EXTRACTED_CLAIM,
    });
  });
}

// Call it before the page asks for My Claims.
export async function serveFakeClaims(
  page: Page,
  { isForbidden = false }: { isForbidden?: boolean } = {},
): Promise<FakeClaimsServer> {
  const seen: FakeClaimsServer = { requests: [], uploads: [] };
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
    const isUpload = request.postData()?.includes('"upload"') ?? false;
    const opened = {
      claim_id: CLAIM_ID,
      claim_number: "CLM-2026-000001",
      state: "opened",
      opened_by: isUpload ? "upload" : "form",
      opened_at: "2026-05-01T09:00:00Z",
      policyholder_name: null,
    };
    claims.unshift(opened);
    return route.fulfill({
      status: 201,
      headers: ALLOW_PAGE,
      json: { ...opened, upload: isUpload ? UPLOAD_GRANT : null },
    });
  });
  await serveUploads(page, seen);
  return seen;
}

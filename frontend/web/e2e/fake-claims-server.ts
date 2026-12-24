import type { Page, Request, Route } from "@playwright/test";

import { onePagePdf } from "./fake-pdf";

// The Claims Handling API at the network edge, for journeys that run the real
// HTTP code. Its answers follow the API's OpenAPI document, whose generated
// schemas the page checks them with. The backend's own tests cover its rules.

export type FakeClaimsServer = {
  readonly requests: Request[];
  // The multipart bodies that reached the bucket.
  readonly uploads: string[];
  // What was asked of the bucket under the API's link.
  readonly downloads: Request[];
  // The bodies of the Reviews.
  readonly reviews: unknown[];
};

const CLAIM_ID = "0197a3b0-0000-7000-8000-000000000001";
// vite.config.ts allows this origin in the CSP, as the web stack does the bucket's.
const BUCKET_URL = "https://intake.invalid/";

// Where the API's link leads, and what is there.
const DOCUMENT_URL = `${BUCKET_URL}claims/document?X-Amz-Signature=signed`;
const PAGE_POINTS = { width: 612, height: 792 } as const;
const BASELINE = 600;
const DOCUMENT = onePagePdf("POLICYHOLDER NAME: Pat Holder", BASELINE);
const LINE = 14;

const ALLOW_PAGE = { "access-control-allow-origin": "*", "cache-control": "no-store" };

const UPLOAD_GRANT = {
  upload_id: "0197a3b0-0000-7000-8000-000000000002",
  url: BUCKET_URL,
  fields: { key: `claims/${CLAIM_ID}/upload`, policy: "signed" },
  expires_at: "2026-05-01T09:15:00Z",
};

const SECOND_UPLOAD_ID = "0197a3b0-0000-7000-8000-000000000003";

type LikelyDuplicate = { readonly claim_number: string; readonly opener: string };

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
      confidence: 0.67,
      boxes: [
        {
          page: 1,
          left: 72 / PAGE_POINTS.width,
          top: (PAGE_POINTS.height - BASELINE - LINE) / PAGE_POINTS.height,
          width: 200 / PAGE_POINTS.width,
          height: (LINE + 4) / PAGE_POINTS.height,
        },
      ],
    },
  ],
  reviewed: [],
  required_fields: ["policyholder_name"],
  warnings: [],
  extraction_failure: null,
  redaction_failed: false,
  document: { url: DOCUMENT_URL, expires_at: "2026-05-01T09:15:00Z" },
  upload_id: UPLOAD_GRANT.upload_id,
  likely_duplicate: null,
};

// The bucket, and the Claim as it is once its document has been read.
async function serveUploads(
  page: Page,
  seen: FakeClaimsServer,
  { likelyDuplicate }: { likelyDuplicate: LikelyDuplicate | null },
): Promise<void> {
  const read = { ...EXTRACTED_CLAIM, likely_duplicate: likelyDuplicate };
  let claim: object = read;
  let uploadId = read.upload_id;
  await page.route(BUCKET_URL, (route) => {
    seen.uploads.push(route.request().postData() ?? "");
    claim = { ...read, upload_id: uploadId };
    return route.fulfill({ status: 204, headers: ALLOW_PAGE });
  });
  await page.route(DOCUMENT_URL, (route) => {
    seen.downloads.push(route.request());
    return route.fulfill({ headers: ALLOW_PAGE, contentType: "application/pdf", body: DOCUMENT });
  });
  await page.route(`**/api/claims/${CLAIM_ID}/proof-of-loss`, (route) => {
    seen.requests.push(route.request());
    uploadId = SECOND_UPLOAD_ID;
    claim = { ...read, state: "opened", fields: [], document: null, upload_id: uploadId };
    return route.fulfill({
      status: 201,
      headers: ALLOW_PAGE,
      json: { ...UPLOAD_GRANT, upload_id: uploadId },
    });
  });
  await page.route(`**/api/claims/${CLAIM_ID}`, (route) => {
    seen.requests.push(route.request());
    return route.fulfill({ headers: ALLOW_PAGE, json: claim });
  });
  await page.route(`**/api/claims/${CLAIM_ID}/review`, (route: Route) => {
    seen.requests.push(route.request());
    seen.reviews.push(route.request().postDataJSON());
    claim = { ...EXTRACTED_CLAIM, state: "reviewed" };
    const { claim_id, claim_number, opened_by, opened_at, policyholder_name } = EXTRACTED_CLAIM;
    return route.fulfill({
      headers: ALLOW_PAGE,
      json: {
        claim_id,
        claim_number,
        opened_by,
        opened_at,
        policyholder_name,
        state: "reviewed",
      },
    });
  });
}

// Call it before the page asks for My Claims.
export async function serveFakeClaims(
  page: Page,
  {
    isForbidden = false,
    likelyDuplicate = null,
  }: { isForbidden?: boolean; likelyDuplicate?: LikelyDuplicate | null } = {},
): Promise<FakeClaimsServer> {
  const seen: FakeClaimsServer = { requests: [], uploads: [], downloads: [], reviews: [] };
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
  await serveUploads(page, seen, { likelyDuplicate });
  return seen;
}

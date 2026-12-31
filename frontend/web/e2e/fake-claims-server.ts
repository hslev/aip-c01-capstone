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
  // The bodies of every saved settlement sheet.
  readonly sheets: unknown[];
  // From now on the Claim has its fields (`isExtracting`).
  readonly finishExtraction: () => void;
};

export const CLAIM_ID = "0197a3b0-0000-7000-8000-000000000001";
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

const FORBIDDEN = {
  type: "Forbidden",
  title: "Forbidden",
  status: 403,
  detail: "Your role doesn't allow this.",
  errors: [],
};

const SECOND_UPLOAD_ID = "0197a3b0-0000-7000-8000-000000000003";

type LikelyDuplicate = { readonly claim_number: string; readonly opener: string };

// What the list and every answer about the Claim say of it.
const OPENED_CLAIM = {
  claim_id: CLAIM_ID,
  claim_number: "CLM-2026-000001",
  state: "opened",
  opened_by: "form",
  opened_at: "2026-05-01T09:00:00Z",
  policyholder_name: null,
  likely_duplicate: null,
};

const EXTRACTED_CLAIM = {
  ...OPENED_CLAIM,
  state: "awaiting_review",
  opened_by: "upload",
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
};

// The bucket, and the permission to send another document. Sending one fills the Claim.
async function serveUploads(
  page: Page,
  { seen, read, currentClaim }: ReturnType<typeof startServer>,
): Promise<void> {
  let uploadId = read.upload_id;
  await page.route(BUCKET_URL, (route) => {
    seen.uploads.push(route.request().postData() ?? "");
    currentClaim.json = { ...read, upload_id: uploadId };
    return route.fulfill({ status: 204, headers: ALLOW_PAGE });
  });
  await page.route(DOCUMENT_URL, (route) => {
    seen.downloads.push(route.request());
    return route.fulfill({ headers: ALLOW_PAGE, contentType: "application/pdf", body: DOCUMENT });
  });
  await page.route(`**/api/claims/${CLAIM_ID}/proof-of-loss`, (route) => {
    seen.requests.push(route.request());
    uploadId = SECOND_UPLOAD_ID;
    currentClaim.json = {
      ...read,
      state: "opened",
      fields: [],
      document: null,
      upload_id: uploadId,
    };
    return route.fulfill({
      status: 201,
      headers: ALLOW_PAGE,
      json: { ...UPLOAD_GRANT, upload_id: uploadId },
    });
  });
}

// The Claim itself, and its Review.
async function serveClaim(
  page: Page,
  { seen, currentClaim }: ReturnType<typeof startServer>,
): Promise<void> {
  await page.route(`**/api/claims/${CLAIM_ID}`, (route) => {
    seen.requests.push(route.request());
    return route.fulfill({ headers: ALLOW_PAGE, json: currentClaim.json });
  });
  await page.route(`**/api/claims/${CLAIM_ID}/review`, (route: Route) => {
    seen.requests.push(route.request());
    seen.reviews.push(route.request().postDataJSON());
    currentClaim.json = { ...EXTRACTED_CLAIM, state: "reviewed" };
    return route.fulfill({
      headers: ALLOW_PAGE,
      json: {
        ...OPENED_CLAIM,
        opened_by: "upload",
        policyholder_name: "Pat Holder",
        state: "reviewed",
      },
    });
  });
}

const EMPTY_SETTLEMENT = {
  sheet: {
    revision: 0,
    items: [],
    facts: {
      full_replacement_cost_cents: null,
      below_floor_limits: "unknown",
      coverage_a_limit_cents: null,
      coverage_a_deductible_cents: null,
      coverage_b_limit_cents: null,
      coverage_b_deductible_cents: null,
      building_type: null,
      occupancy: null,
    },
  },
  warnings: [],
};

// Its settlement: a sheet that takes whatever it is sent.
async function serveSettlement(page: Page, seen: FakeClaimsServer): Promise<void> {
  let settlement = EMPTY_SETTLEMENT;
  await page.route(`**/api/claims/${CLAIM_ID}/settlement`, (route) =>
    route.fulfill({ headers: ALLOW_PAGE, json: settlement }),
  );
  await page.route(`**/api/claims/${CLAIM_ID}/settlement/sheet`, (route) => {
    const sheet: typeof EMPTY_SETTLEMENT.sheet = route.request().postDataJSON();
    seen.sheets.push(sheet);
    settlement = { ...settlement, sheet: { ...sheet, revision: sheet.revision + 1 } };
    return route.fulfill({ headers: ALLOW_PAGE, json: settlement });
  });
}

function startServer({
  isExtracting,
  likelyDuplicate,
}: {
  isExtracting: boolean;
  likelyDuplicate: LikelyDuplicate | null;
}) {
  const read = { ...EXTRACTED_CLAIM, likely_duplicate: likelyDuplicate };
  const currentClaim: { json: object } = {
    json: isExtracting
      ? { ...read, state: "extracting", policyholder_name: null, fields: [] }
      : read,
  };
  const seen: FakeClaimsServer = {
    requests: [],
    uploads: [],
    downloads: [],
    reviews: [],
    sheets: [],
    finishExtraction: () => {
      currentClaim.json = read;
    },
  };
  return { seen, read, currentClaim };
}

// Call it before the page asks for My Claims.
export async function serveFakeClaims(
  page: Page,
  {
    isForbidden = false,
    isExtracting = false,
    likelyDuplicate = null,
  }: {
    isForbidden?: boolean;
    isExtracting?: boolean;
    likelyDuplicate?: LikelyDuplicate | null;
  } = {},
): Promise<FakeClaimsServer> {
  const server = startServer({ isExtracting, likelyDuplicate });
  const { seen } = server;
  const claims: object[] = [];

  await page.route("**/api/claims", (route) => {
    const request = route.request();
    seen.requests.push(request);
    if (isForbidden) {
      return route.fulfill({
        status: 403,
        headers: ALLOW_PAGE,
        contentType: "application/problem+json",
        body: JSON.stringify(FORBIDDEN),
      });
    }
    if (request.method() !== "POST") {
      return route.fulfill({ headers: ALLOW_PAGE, json: { claims, next_cursor: null } });
    }
    const isUpload = request.postData()?.includes('"upload"') ?? false;
    const opened = { ...OPENED_CLAIM, opened_by: isUpload ? "upload" : "form" };
    claims.unshift(opened);
    return route.fulfill({
      status: 201,
      headers: ALLOW_PAGE,
      json: { ...opened, upload: isUpload ? UPLOAD_GRANT : null },
    });
  });
  await serveUploads(page, server);
  await serveClaim(page, server);
  await serveSettlement(page, seen);
  return seen;
}

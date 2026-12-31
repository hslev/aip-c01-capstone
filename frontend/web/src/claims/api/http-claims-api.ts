// Before the generated schemas are built: see zod-setup.ts.
import "@/zod-setup";
import {
  ClaimDetail as ClaimDetailSchema,
  ClaimPage as ClaimPageSchema,
  ClaimSummary as ClaimSummarySchema,
  OpenedClaim as OpenedClaimSchema,
  Settlement as SettlementSchema,
  UploadGrant as UploadGrantSchema,
} from "@capstone/api-client";
import type { z } from "zod";

import {
  ApiError,
  type ApiFailure,
  createHttpClient,
  type HttpClient,
  type HttpClientOptions,
  postForm,
} from "@/shared/api";
import { openPdf } from "@/shared/pdf";

import {
  type ClaimDetail,
  claimId,
  type ClaimId,
  type ClaimsApi,
  type ClaimSummary,
  toOpenClaimRequest,
  type UploadGrant,
  uploadId,
} from "./claims-api";
import { listenForChanges } from "./live-updates";

function toSummary(answer: z.output<typeof ClaimSummarySchema>): ClaimSummary {
  return {
    id: claimId(answer.claim_id),
    claimNumber: answer.claim_number,
    state: answer.state,
    policyholderName: answer.policyholder_name,
    likelyDuplicate:
      answer.likely_duplicate === null
        ? null
        : {
            claimNumber: answer.likely_duplicate.claim_number,
            opener: answer.likely_duplicate.opener,
          },
  };
}

function toDetail(answer: z.output<typeof ClaimDetailSchema>): ClaimDetail {
  return {
    ...toSummary(answer),
    uploadId: answer.upload_id === null ? null : uploadId(answer.upload_id),
    fields: answer.fields,
    reviewed: answer.reviewed,
    requiredFields: answer.required_fields,
    warnings: answer.warnings,
    extractionFailure: answer.extraction_failure,
    hasRedactionFailed: answer.redaction_failed,
    hasDocument: answer.document !== null,
  };
}

function toGrant(answer: z.output<typeof UploadGrantSchema>): UploadGrant {
  return { uploadId: uploadId(answer.upload_id), url: answer.url, fields: answer.fields };
}

const HTTP_MULTIPLE_CHOICES = 300;
const HTTP_BAD_REQUEST = 400;
const HTTP_SERVER_ERROR = 500;

// Reads a file by a link that carries its own permission, so without a token.
async function download(url: string, fetchFn: FetchFn): Promise<ArrayBuffer> {
  let response: Response;
  try {
    response = await fetchFn(new Request(url));
  } catch (error) {
    throw new ApiError({ kind: "Unavailable" }, { cause: error });
  }
  if (!response.ok) {
    const isAway = response.status >= HTTP_SERVER_ERROR;
    // Anything else is most likely a link that ran out: trying again gets a new one.
    throw new ApiError({ kind: isAway ? "Unavailable" : "UpstreamFailed" });
  }
  return response.arrayBuffer();
}

// S3 answers an upload in XML, so its status has to do.
function uploadFailure(status: number): ApiFailure {
  if (status >= HTTP_SERVER_ERROR) {
    return { kind: "Unavailable" };
  }
  // 400: too large or empty. 403: most likely the grant ran out, and trying again
  // gets a new one.
  return status === HTTP_BAD_REQUEST
    ? { kind: "InvalidInput", errors: [] }
    : { kind: "UpstreamFailed" };
}

type FetchFn = NonNullable<HttpClientOptions["fetchFn"]>;

export type HttpClaimsApiOptions = HttpClientOptions & {
  // The site's WebSocket.
  readonly liveUrl: string;
  // Injectable so tests can take a document without a server.
  readonly postFormFn?: typeof postForm;
  // Injectable so tests can open one without a browser.
  readonly openPdfFn?: typeof openPdf;
};

// Everything about one Claim that is already open.
function reviewMethods(
  http: HttpClient,
  { fetchFn, openPdfFn }: { fetchFn: FetchFn; openPdfFn: typeof openPdf },
): Pick<ClaimsApi, "getClaim" | "getDocument" | "submitReview"> {
  const askForClaim = (id: ClaimId) =>
    http.request(`/claims/${encodeURIComponent(id)}`, ClaimDetailSchema);
  return {
    getClaim: async (id) => toDetail(await askForClaim(id)),
    getDocument: async (id) => {
      // Asked for again, because its link works for a few minutes only.
      const { document } = await askForClaim(id);
      if (document === null) {
        throw new ApiError({ kind: "NotFound" });
      }
      const bytes = await download(document.url, fetchFn);
      try {
        return await openPdfFn(bytes);
      } catch (error) {
        // Not a PDF, or a broken one. Trying again won't mend it.
        throw new ApiError({ kind: "InvalidInput", errors: [] }, { cause: error });
      }
    },
    submitReview: async (id, review) => {
      const reviewed = await http.request(
        `/claims/${encodeURIComponent(id)}/review`,
        ClaimSummarySchema,
        {
          method: "POST",
          body: {
            fields: review.decisions,
            upload_id: review.uploadId,
            duplicate_acknowledged: review.isDuplicateAcknowledged,
          },
        },
      );
      return toSummary(reviewed);
    },
  };
}

function settlementPath(id: ClaimId): string {
  return `/claims/${encodeURIComponent(id)}/settlement`;
}

// The settlement needs no translation: see settlement.ts.
function settlementMethods(
  http: HttpClient,
): Pick<ClaimsApi, "getSettlement" | "replaceSettlementSheet"> {
  return {
    getSettlement: async (id) => http.request(settlementPath(id), SettlementSchema),
    replaceSettlementSheet: async (id, { revision, items, facts }) =>
      http.request(`${settlementPath(id)}/sheet`, SettlementSchema, {
        method: "PUT",
        body: { revision, items, facts },
      }),
  };
}

// Straight to the bucket, not through the API.
function uploadWith(postFormFn: typeof postForm): ClaimsApi["uploadDocument"] {
  return async ({ url, fields }, document, onProgress) => {
    const status = await postFormFn({ url, fields, file: document, onProgress });
    if (status >= HTTP_MULTIPLE_CHOICES) {
      throw new ApiError(uploadFailure(status));
    }
  };
}

// The Claims Handling API over HTTP (backend/claims-handling/api).
export function createHttpClaimsApi({
  postFormFn = postForm,
  openPdfFn = openPdf,
  fetchFn = (request) => fetch(request),
  liveUrl,
  ...options
}: HttpClaimsApiOptions): ClaimsApi {
  const http = createHttpClient({ ...options, fetchFn });
  return {
    listClaims: async (cursor) => {
      const query = cursor === null ? "" : `?${new URLSearchParams({ cursor }).toString()}`;
      const page = await http.request(`/claims${query}`, ClaimPageSchema);
      return { claims: page.claims.map(toSummary), nextCursor: page.next_cursor };
    },
    openClaimByForm: async (details, idempotencyKey) => {
      const opened = await http.request("/claims", ClaimSummarySchema, {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: toOpenClaimRequest(details),
      });
      return toSummary(opened);
    },
    openClaimByUpload: async (idempotencyKey) => {
      const opened = await http.request("/claims", OpenedClaimSchema, {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: { opened_by: "upload" },
      });
      if (opened.upload === null) {
        throw new ApiError({ kind: "Unexpected" });
      }
      return { claim: toSummary(opened), grant: toGrant(opened.upload) };
    },
    attachDocument: async (id, idempotencyKey) => {
      const grant = await http.request(
        `/claims/${encodeURIComponent(id)}/proof-of-loss`,
        UploadGrantSchema,
        { method: "POST", headers: { "Idempotency-Key": idempotencyKey } },
      );
      return toGrant(grant);
    },
    uploadDocument: uploadWith(postFormFn),
    ...reviewMethods(http, { fetchFn, openPdfFn }),
    ...settlementMethods(http),
    onClaimsChanged: (onNews) =>
      listenForChanges(onNews, { url: liveUrl, idToken: options.idToken }),
  };
}

// Before the generated schemas are built: see zod-setup.ts.
import "@/zod-setup";
import {
  ClaimDetail as ClaimDetailSchema,
  ClaimPage as ClaimPageSchema,
  ClaimSummary as ClaimSummarySchema,
  OpenedClaim as OpenedClaimSchema,
} from "@capstone/api-client";
import type { z } from "zod";

import {
  ApiError,
  type ApiFailure,
  createHttpClient,
  type HttpClientOptions,
  postForm,
} from "@/shared/api";

import {
  type ClaimDetail,
  claimId,
  type ClaimsApi,
  type ClaimSummary,
  toOpenClaimRequest,
} from "./claims-api";

function toSummary(answer: z.output<typeof ClaimSummarySchema>): ClaimSummary {
  return {
    id: claimId(answer.claim_id),
    claimNumber: answer.claim_number,
    state: answer.state,
    policyholderName: answer.policyholder_name,
  };
}

function toDetail(answer: z.output<typeof ClaimDetailSchema>): ClaimDetail {
  return {
    ...toSummary(answer),
    openedBy: answer.opened_by,
    fields: answer.fields.map(({ field, origin, raw, normalised, confidence }) => ({
      field,
      origin,
      raw,
      normalised,
      confidence,
    })),
  };
}

const HTTP_MULTIPLE_CHOICES = 300;
const HTTP_BAD_REQUEST = 400;
const HTTP_SERVER_ERROR = 500;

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

export type HttpClaimsApiOptions = HttpClientOptions & {
  // Injectable so tests can take a document without a server.
  readonly postFormFn?: typeof postForm;
};

// The Claims Handling API over HTTP (backend/claims-handling/api).
export function createHttpClaimsApi({
  postFormFn = postForm,
  ...options
}: HttpClaimsApiOptions): ClaimsApi {
  const http = createHttpClient(options);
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
      const { url, fields } = opened.upload;
      return { claim: toSummary(opened), grant: { url, fields } };
    },
    uploadDocument: async (grant, document, onProgress) => {
      const status = await postFormFn({ ...grant, file: document, onProgress });
      if (status >= HTTP_MULTIPLE_CHOICES) {
        throw new ApiError(uploadFailure(status));
      }
    },
    getClaim: async (id) => {
      return toDetail(await http.request(`/claims/${encodeURIComponent(id)}`, ClaimDetailSchema));
    },
  };
}

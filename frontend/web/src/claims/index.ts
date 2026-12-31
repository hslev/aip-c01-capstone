// Claims Handling feature folder. This file is its public interface.
export type {
  ClaimId,
  ClaimsApi,
  ClaimSummary,
  ReviewDecisions,
  ReviewSubmission,
} from "./api/claims-api";
export { claimId, uploadId } from "./api/claims-api";
export type { Settlement } from "./api/settlement";
export { ClaimsProvider } from "./claims-provider";
export { ClaimsSearch } from "./claims-search";
export { createFakeClaimsApi, type FakeClaim } from "./api/fake-claims-api";
export { SAMPLE_CLAIMS } from "./api/sample-claims";
export { createHttpClaimsApi } from "./api/http-claims-api";
export { ClaimsPage } from "./ui/claims-page";

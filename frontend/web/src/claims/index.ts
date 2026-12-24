// Claims Handling feature folder. This file is its public interface.
export type { ClaimId, ClaimsApi, ClaimSummary } from "./api/claims-api";
export { claimId, ClaimsApiProvider } from "./api/claims-api";
export { ClaimsSearch } from "./claims-search";
export { createFakeClaimsApi } from "./api/fake-claims-api";
export { createHttpClaimsApi } from "./api/http-claims-api";
export { ClaimsPage } from "./ui/claims-page";

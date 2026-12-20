import { useClaimsApi } from "../api/claims-api";

// Planted: a ui file calling the api layer directly, skipping hooks/.
export const plantedSkipHooks = useClaimsApi;

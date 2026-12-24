import { type InfiniteData, type QueryClient, useInfiniteQuery } from "@tanstack/react-query";

import { failureOf } from "@/shared/api";

import { type ClaimPage, type ClaimSummary, useClaimsApi } from "../api/claims-api";

// What `ui/` needs of the api layer, which it never imports itself.
export type { ApiFailure, FieldProblem } from "@/shared/api";
export type { ClaimId, ClaimState, ClaimSummary, LikelyDuplicate } from "../api/claims-api";

export const CLAIMS_QUERY_KEY = ["claims"] as const;

// The loaded list says about a Claim what was just learned about it elsewhere.
export function updateClaimInList(
  queryClient: QueryClient,
  { id, state, policyholderName, likelyDuplicate }: ClaimSummary,
): void {
  queryClient.setQueryData<InfiniteData<ClaimPage>>(
    CLAIMS_QUERY_KEY,
    (list) =>
      list && {
        ...list,
        pages: list.pages.map((page) => ({
          ...page,
          claims: page.claims.map((claim) =>
            claim.id === id ? { ...claim, state, policyholderName, likelyDuplicate } : claim,
          ),
        })),
      },
  );
}

const FIRST_PAGE: string | null = null;

// The caller's own Claims, page by page. Server state goes through TanStack
// Query here, so pages never call the api.
export function useClaims() {
  const api = useClaimsApi();
  const query = useInfiniteQuery({
    queryKey: CLAIMS_QUERY_KEY,
    queryFn: ({ pageParam }) => api.listClaims(pageParam),
    initialPageParam: FIRST_PAGE,
    getNextPageParam: (last) => last.nextCursor,
  });
  return {
    // undefined until the first page has arrived.
    claims: query.data?.pages.flatMap((page) => page.claims),
    failure: query.isError ? failureOf(query.error) : null,
    isLoading: query.isPending,
    // Failed at least once and trying again by itself.
    isWaiting: query.isFetching && query.failureCount > 0,
    hasOlder: query.hasNextPage,
    isLoadingOlder: query.isFetchingNextPage,
    loadOlder: () => {
      void query.fetchNextPage();
    },
  };
}

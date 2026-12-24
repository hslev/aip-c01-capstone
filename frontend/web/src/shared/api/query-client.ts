import { QueryClient } from "@tanstack/react-query";

import { failureOf } from "./api-error";

// The database sleeps when nobody uses it and takes about 15 s to wake; until
// then every call answers Unavailable. These waits add up to about 30 s.
const RETRY_WAITS_MS = [1000, 2000, 4000, 8000, 8000, 8000] as const;

function shouldRetry(failureCount: number, error: unknown): boolean {
  return failureOf(error).kind === "Unavailable" && failureCount < RETRY_WAITS_MS.length;
}

// The app's one cache of server data. It retries only what waiting can fix.
// Mutations retry too, so each must be safe to send twice: give it an
// idempotency key that stays the same across its retries.
export function createQueryClient({
  waitMs = (attempt) => RETRY_WAITS_MS[attempt] ?? 0,
}: { waitMs?: (attempt: number) => number } = {}): QueryClient {
  const policy = { retry: shouldRetry, retryDelay: waitMs };
  return new QueryClient({ defaultOptions: { queries: policy, mutations: policy } });
}

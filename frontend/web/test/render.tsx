import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderResult } from "@testing-library/react";
import type { ReactNode } from "react";

import { type Api, ApiProvider } from "@/shared/api";

// Renders `ui` with the providers the app wraps it in: an injected api and a
// fresh query cache per test (no retries, so a failing call fails the test fast).
export function renderWithApi(ui: ReactNode, { api }: { api: Api }): RenderResult {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <ApiProvider api={api}>{ui}</ApiProvider>
    </QueryClientProvider>,
  );
}

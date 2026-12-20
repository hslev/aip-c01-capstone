import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderResult } from "@testing-library/react";
import type { ReactNode } from "react";

// Renders `ui` inside a fresh query cache per test (no retries, so a failing
// call fails the test fast). The cache is the outermost provider, as in
// main.tsx; the test wraps `ui` in the feature's api provider with a fake.
export function renderWithQueryClient(ui: ReactNode): RenderResult {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

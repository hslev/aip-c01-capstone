// Must stay the first import: see zod-setup.ts.
import "@/zod-setup";
import "@/styles/app.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { ClaimsApiProvider, createFakeClaimsApi } from "@/claims";
import { router } from "@/router";
import { loadConfig } from "@/shared/config";
import { DevPanelGate } from "@/shared/dev-panel";

const rootElement = document.querySelector("#root");
if (rootElement === null) {
  throw new Error("index.html has no #root element");
}

// Fails startup loudly if config.json is missing or malformed.
const config = await loadConfig();

// Only the fake api exists until #12 adds the HTTP one (built from the config
// above); the fake then stays as demo mode and backs the Playwright journeys.
const claimsApi = createFakeClaimsApi({
  claims: [{ id: "demo-1", summary: "Demo claim: **water damage** to the ground floor." }],
});
const queryClient = new QueryClient();

createRoot(rootElement).render(
  <StrictMode>
    {/* The query cache is outermost, then each feature's api; test/render.tsx matches. */}
    <QueryClientProvider client={queryClient}>
      <ClaimsApiProvider api={claimsApi}>
        <RouterProvider router={router} />
        {/* Beside the router, so it renders last and is the last Tab stop. */}
        <DevPanelGate
          config={config}
          loadTools={async () => (await import("@/dev-tools")).devTools}
        />
      </ClaimsApiProvider>
    </QueryClientProvider>
  </StrictMode>,
);

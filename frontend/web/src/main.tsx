// Must stay the first import: see zod-setup.ts.
import "@/zod-setup";
import "@/styles/app.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { router } from "@/router";
import { ApiProvider, createFakeApi } from "@/shared/api";
import { loadConfig } from "@/shared/config";

const rootElement = document.querySelector("#root");
if (rootElement === null) {
  throw new Error("index.html has no #root element");
}

// Fails startup loudly if config.json is missing or malformed.
await loadConfig();

// Only the fake api exists until #12 adds the HTTP one (built from the config
// above); the fake then stays as demo mode and backs the Playwright journeys.
const api = createFakeApi({
  claims: [{ id: "demo-1", summary: "Demo claim: **water damage** to the ground floor." }],
});
const queryClient = new QueryClient();

createRoot(rootElement).render(
  <StrictMode>
    <ApiProvider api={api}>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </ApiProvider>
  </StrictMode>,
);

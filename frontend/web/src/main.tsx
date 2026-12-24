// Must stay the first import: see zod-setup.ts.
import "@/zod-setup";
import "@/styles/app.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { ClaimsApiProvider, createFakeClaimsApi } from "@/claims";
import { router } from "@/router";
import { AuthApiProvider, AuthGate, createCognitoAuthApi, createFakeAuthApi } from "@/shared/auth";
import { loadConfig } from "@/shared/config";
import { DevPanelGate } from "@/shared/dev-panel";

const rootElement = document.querySelector("#root");
if (rootElement === null) {
  throw new Error("index.html has no #root element");
}

// Fails startup loudly if config.json is missing or malformed.
const config = await loadConfig();

// Demo mode: `local` has no Cognito, so it starts signed in with sample data.
const isDemo = config.environment === "local";
const authApi = isDemo
  ? createFakeAuthApi({ user: { displayName: "Demo Adjuster" }, signedIn: true })
  : createCognitoAuthApi(config.cognito, globalThis.location.origin);

// Only the fake api exists until the Claims API adds the HTTP one, so a deployed
// site shows an empty My Claims.
const claimsApi = createFakeClaimsApi({
  claims: isDemo
    ? [{ id: "demo-1", summary: "Demo claim: **water damage** to the ground floor." }]
    : [],
});
const queryClient = new QueryClient();

createRoot(rootElement).render(
  <StrictMode>
    {/* The query cache is outermost, then each feature's api; test/render.tsx matches. */}
    <QueryClientProvider client={queryClient}>
      <AuthApiProvider api={authApi}>
        <ClaimsApiProvider api={claimsApi}>
          <AuthGate>
            <RouterProvider router={router} />
          </AuthGate>
          {/* Beside the router, so it renders last and is the last Tab stop. */}
          <DevPanelGate
            config={config}
            loadTools={async () => (await import("@/dev-tools")).devTools}
          />
        </ClaimsApiProvider>
      </AuthApiProvider>
    </QueryClientProvider>
  </StrictMode>,
);

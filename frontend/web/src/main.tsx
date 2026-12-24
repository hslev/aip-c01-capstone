// Must stay the first import: see zod-setup.ts.
import "@/zod-setup";
import "@/styles/app.css";

import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { ClaimsProvider, createFakeClaimsApi, createHttpClaimsApi } from "@/claims";
import { router } from "@/router";
import { createQueryClient } from "@/shared/api";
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

const claimsApi = isDemo
  ? createFakeClaimsApi({
      claims: [
        {
          id: "demo-1",
          claimNumber: "CLM-2026-000001",
          state: "awaiting_review",
          policyholderName: "Demo Policyholder",
        },
      ],
      readMs: 1500,
    })
  : createHttpClaimsApi({
      baseUrl: config.apiUrl,
      liveUrl: config.liveUrl,
      idToken: authApi.idToken,
    });
const queryClient = createQueryClient();

createRoot(rootElement).render(
  <StrictMode>
    {/* The query cache is outermost, then each feature's api; test/render.tsx matches. */}
    <QueryClientProvider client={queryClient}>
      <AuthApiProvider api={authApi}>
        <ClaimsProvider api={claimsApi}>
          <AuthGate>
            <RouterProvider router={router} />
          </AuthGate>
          {/* Beside the router, so it renders last and is the last Tab stop. */}
          <DevPanelGate
            config={config}
            loadTools={async () => (await import("@/dev-tools")).devTools}
          />
        </ClaimsProvider>
      </AuthApiProvider>
    </QueryClientProvider>
  </StrictMode>,
);

// Must stay the first import: see zod-setup.ts.
import "@/zod-setup";
import "@/styles/app.css";
// PROTOTYPE (#138): before the router, which must not see its search params.
import { current, forget, ownName, proto } from "@/shared/persona-prototype/persona";

import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { type ClaimsApi, ClaimsProvider, createFakeClaimsApi } from "@/claims";
import { router } from "@/router";
import { createQueryClient } from "@/shared/api";
import { AuthApiProvider, AuthGate, createFakeAuthApi } from "@/shared/auth";
import { loadConfig } from "@/shared/config";
import { ApiError } from "@/shared/api";
import { DevPanelGate } from "@/shared/dev-panel";
import { PersonaStart, PrototypeBar } from "@/shared/persona-prototype/page";

const rootElement = document.querySelector("#root");
if (rootElement === null) {
  throw new Error("index.html has no #root element");
}

// Fails startup loudly if config.json is missing or malformed.
const config = await loadConfig();

// PROTOTYPE (#138): always the fakes, also when the bar says "dev".
const fakeAuth = createFakeAuthApi({
  user: { displayName: current?.name ?? ownName },
  signedIn: true,
});
const authApi = {
  ...fakeAuth,
  signOut: () => {
    forget();
    return fakeAuth.signOut();
  },
  signIn: () => {
    location.reload();
    return Promise.resolve();
  },
};

const samples = [
  {
    owner: "adjuster-tx",
    id: "demo-3",
    claimNumber: "CLM-2026-000003",
    state: "awaiting_review",
    policyholderName: "Owen Tran",
  },
  {
    owner: "adjuster-fl",
    id: "demo-2",
    claimNumber: "CLM-2026-000002",
    state: "reviewed",
    policyholderName: "Ida Novak",
  },
  {
    owner: "adjuster-fl",
    id: "demo-1",
    claimNumber: "CLM-2026-000001",
    state: "awaiting_review",
    policyholderName: "Marisol Vance",
  },
] as const;
const fakeClaims = createFakeClaimsApi({
  claims: samples.filter(({ owner }) => owner === current?.id),
  readMs: 1500,
});
const refuse = () => Promise.reject(new ApiError({ kind: "Forbidden" }));
const claimsApi: ClaimsApi =
  current?.role === "adjuster"
    ? fakeClaims
    : { ...fakeClaims, listClaims: refuse, getClaim: refuse, getDocument: refuse };
const queryClient = createQueryClient();

createRoot(rootElement).render(
  <StrictMode>
    {/* The query cache is outermost, then each feature's api; test/render.tsx matches. */}
    <QueryClientProvider client={queryClient}>
      <AuthApiProvider api={authApi}>
        <ClaimsProvider api={claimsApi}>
          <AuthGate>
            <PersonaStart>
              <RouterProvider router={router} />
            </PersonaStart>
          </AuthGate>
          {/* Beside the router, so it renders last and is the last Tab stop. */}
          <DevPanelGate
            config={{ ...config, environment: proto.env }}
            loadTools={async () => (await import("@/dev-tools")).devTools}
          />
          <PrototypeBar />
        </ClaimsProvider>
      </AuthApiProvider>
    </QueryClientProvider>
  </StrictMode>,
);

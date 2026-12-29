// Must stay the first import: see zod-setup.ts.
import "@/zod-setup";
import "@/styles/app.css";

import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { ClaimsProvider, createHttpClaimsApi } from "@/claims";
import { createDemo } from "@/demo";
import { router } from "@/router";
import { createQueryClient } from "@/shared/api";
import { AuthApiProvider, AuthGate, createCognitoAuthApi } from "@/shared/auth";
import { loadConfig } from "@/shared/config";
import { DevPanelGate } from "@/shared/dev-panel";

const rootElement = document.querySelector("#root");
if (rootElement === null) {
  throw new Error("index.html has no #root element");
}

// Fails startup loudly if config.json is missing or malformed.
const config = await loadConfig();

const demo = config.environment === "local" ? createDemo() : null;
const authApi = demo?.authApi ?? createCognitoAuthApi(config.cognito, globalThis.location.origin);
const claimsApi =
  demo?.claimsApi ??
  createHttpClaimsApi({
    baseUrl: config.apiUrl,
    liveUrl: config.liveUrl,
    idToken: authApi.idToken,
  });
// Only demo mode can switch Persona so far.
const personaSwitch = demo?.personaSwitch ?? null;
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
            loadTools={async () => (await import("@/dev-tools")).createDevTools({ personaSwitch })}
          />
        </ClaimsProvider>
      </AuthApiProvider>
    </QueryClientProvider>
  </StrictMode>,
);

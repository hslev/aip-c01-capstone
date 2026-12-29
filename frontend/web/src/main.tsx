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
import { type AuthApi, AuthApiProvider, AuthGate, createCognitoAuthApi } from "@/shared/auth";
import { loadConfig } from "@/shared/config";
import { DevPanelGate } from "@/shared/dev-panel";
import { createPersonaSession, PersonaGate, type PersonaSwitch } from "@/shared/persona";

const rootElement = document.querySelector("#root");
if (rootElement === null) {
  throw new Error("index.html has no #root element");
}

// Fails startup loudly if config.json is missing or malformed.
const config = await loadConfig();

const demo = config.environment === "local" ? createDemo() : null;

// The real sign-in. Only in `dev` may a developer also become a Persona.
function createDeployedSignIn(): { authApi: AuthApi; personaSwitch: PersonaSwitch | null } {
  const own = createCognitoAuthApi(config.cognito, globalThis.location.origin);
  return config.environment === "dev"
    ? createPersonaSession({ own, devToolsUrl: config.devToolsUrl })
    : { authApi: own, personaSwitch: null };
}

const { authApi, personaSwitch } = demo ?? createDeployedSignIn();
const claimsApi =
  demo?.claimsApi ??
  createHttpClaimsApi({
    baseUrl: config.apiUrl,
    liveUrl: config.liveUrl,
    idToken: authApi.idToken,
  });
const queryClient = createQueryClient();
const app = <RouterProvider router={router} />;

createRoot(rootElement).render(
  <StrictMode>
    {/* The query cache is outermost, then each feature's api; test/render.tsx matches. */}
    <QueryClientProvider client={queryClient}>
      <AuthApiProvider api={authApi}>
        <ClaimsProvider api={claimsApi}>
          <AuthGate>
            {personaSwitch === null ? (
              app
            ) : (
              <PersonaGate personaSwitch={personaSwitch}>{app}</PersonaGate>
            )}
          </AuthGate>
          {/* Beside the gates, so it is there on their pages too. It renders last and is the last Tab stop. */}
          <DevPanelGate
            config={config}
            loadTools={async () => (await import("@/dev-tools")).createDevTools({ personaSwitch })}
          />
        </ClaimsProvider>
      </AuthApiProvider>
    </QueryClientProvider>
  </StrictMode>,
);

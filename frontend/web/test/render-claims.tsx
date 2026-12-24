import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import type { RenderResult } from "@testing-library/react";
import type { ReactNode } from "react";

import { type ClaimsApi, ClaimsProvider, ClaimsPage, ClaimsSearch } from "@/claims";

import { renderWithQueryClient } from "./render";

// Renders the claims route at `url` over `api`, in a router of its own: the open
// Claim is in the address. `src/router.tsx` wires the same page for the app, and
// the Playwright journeys go through that one.
export function renderClaims(
  api: ClaimsApi,
  {
    url = "/",
    renderUi = renderWithQueryClient,
  }: { url?: string; renderUi?: (ui: ReactNode) => RenderResult } = {},
) {
  const rootRoute = createRootRoute();
  const claimsRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/",
    validateSearch: ClaimsSearch,
    component: function TestClaimsRoute() {
      const { open } = claimsRoute.useSearch();
      const navigate = claimsRoute.useNavigate();
      return (
        <ClaimsPage
          openClaim={open}
          onOpenClaim={(id) => {
            void navigate({ search: { open: id } });
          }}
          onShowList={() => {
            void navigate({ search: {} });
          }}
          pollMs={5}
        />
      );
    },
  });
  const router = createRouter({
    routeTree: rootRoute.addChildren([claimsRoute]),
    history: createMemoryHistory({ initialEntries: [url] }),
  });
  renderUi(
    <ClaimsProvider api={api}>
      <RouterProvider router={router} />
    </ClaimsProvider>,
  );
  return router;
}

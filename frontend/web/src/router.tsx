import { createRootRoute, createRoute, createRouter, Link, Outlet } from "@tanstack/react-router";

import { ClaimsPage } from "@/claims";
import { PortfolioPage } from "@/portfolio";

// Code-based routes: no generated route tree to keep in sync. Revisit
// file-based routing (with a gen-check) once there are more than a handful.
const rootRoute = createRootRoute({
  component: function AppLayout() {
    return (
      <div className="mx-auto max-w-4xl p-6">
        <nav className="mb-6 flex gap-4">
          <Link to="/">Claims</Link>
          <Link to="/portfolio">Portfolio</Link>
        </nav>
        <Outlet />
      </div>
    );
  },
});

const claimsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  component: ClaimsPage,
});

const portfolioRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/portfolio",
  component: PortfolioPage,
});

export const router = createRouter({
  routeTree: rootRoute.addChildren([claimsRoute, portfolioRoute]),
});

// Registers the route tree with TanStack Router, so links and params are type-checked.
declare module "@tanstack/react-router" {
  // oxlint-disable-next-line typescript/consistent-type-definitions -- module augmentation needs interface merging (expires 2027-06-30)
  interface Register {
    router: typeof router;
  }
}

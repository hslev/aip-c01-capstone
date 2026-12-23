import {
  createRootRoute,
  createRoute,
  createRouter,
  type ErrorComponentProps,
  Link,
  Outlet,
} from "@tanstack/react-router";

import { ClaimsPage } from "@/claims";
import { PortfolioPage } from "@/portfolio";

// Shown in place of a route whose loader or component throws. The error text
// stays out of the page: it may hold internals, and is logged to the console.
function RouteError({ error }: ErrorComponentProps) {
  console.error(error);
  return (
    <p role="alert" className="text-destructive">
      Something went wrong loading this page. Reload to try again.
    </p>
  );
}

// Code-based routes: no generated route tree to keep in sync. Revisit
// file-based routing (with a gen-check) once there are more than a handful.
const rootRoute = createRootRoute({
  component: function AppLayout() {
    return (
      <div className="mx-auto max-w-7xl p-6">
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
  // PROTOTYPE: variant switcher params (#101).
  validateSearch: (s: Record<string, unknown>) => ({
    ...(typeof s["variant"] === "string" ? { variant: s["variant"] } : {}),
    ...(s["scenario"] === "clean" || s["scenario"] === "duplicate" || s["scenario"] === "failed"
      ? { scenario: s["scenario"] }
      : {}),
    ...(s["stage"] === "start" || s["stage"] === "review" ? { stage: s["stage"] } : {}),
    ...(typeof s["threshold"] === "number" ? { threshold: s["threshold"] } : {}),
    ...(typeof s["open"] === "string" ? { open: s["open"] } : {}),
  }),
});

const portfolioRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/portfolio",
  component: PortfolioPage,
});

export const router = createRouter({
  routeTree: rootRoute.addChildren([claimsRoute, portfolioRoute]),
  // Every route falls back to it unless it sets its own errorComponent.
  defaultErrorComponent: RouteError,
});

// Registers the route tree with TanStack Router, so links and params are type-checked.
declare module "@tanstack/react-router" {
  // oxlint-disable-next-line typescript/consistent-type-definitions -- module augmentation needs interface merging (expires 2027-06-30)
  interface Register {
    router: typeof router;
  }
}

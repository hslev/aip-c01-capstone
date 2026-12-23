import {
  createRootRoute,
  createRoute,
  createRouter,
  type ErrorComponentProps,
  Link,
  Outlet,
} from "@tanstack/react-router";

import { ClaimsPage } from "@/claims";
import { PrototypeDevPanel, prototypeSearchSchema, PrototypeSpecimen } from "@/dev-panel-prototype";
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
  // PROTOTYPE (#85): ?palette=&scheme= for the theme prototype.
  validateSearch: prototypeSearchSchema,
  component: function AppLayout() {
    return (
      <div className="mx-auto max-w-4xl p-6">
        <nav className="mb-6 flex gap-4">
          <Link to="/" search={(prev) => prev}>
            Claims
          </Link>
          <Link to="/portfolio" search={(prev) => prev}>
            Portfolio
          </Link>
        </nav>
        <Outlet />
        {/* PROTOTYPE (#79, #85): never in a production-mode build. */}
        {import.meta.env.MODE !== "production" && <PrototypeSpecimen />}
        {import.meta.env.MODE !== "production" && <PrototypeDevPanel />}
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

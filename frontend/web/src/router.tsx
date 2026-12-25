import {
  createRootRoute,
  createRoute,
  createRouter,
  type ErrorComponentProps,
  Link,
  Outlet,
} from "@tanstack/react-router";

import { ClaimsPage, ClaimsSearch } from "@/claims";
import { PortfolioPage } from "@/portfolio";
import { UserMenu } from "@/shared/auth";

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
      <div className="mx-auto max-w-6xl p-6">
        <header className="mb-6 flex items-center justify-between gap-4">
          <nav className="flex gap-4">
            <Link to="/">My Claims</Link>
            <Link to="/portfolio">Portfolio</Link>
          </nav>
          <UserMenu />
        </header>
        <Outlet />
      </div>
    );
  },
});

const claimsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  validateSearch: ClaimsSearch,
  component: function ClaimsRoute() {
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
      />
    );
  },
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

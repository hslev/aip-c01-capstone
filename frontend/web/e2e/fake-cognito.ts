import type { Page, Request } from "@playwright/test";

import devConfig from "../dev/config.json" with { type: "json" };

// A stand-in for the deployed site's Cognito, at the network edge: the page runs
// the real sign-in code against these answers. Their shape follows Cognito's
// docs for managed login (/oauth2/authorize, /oauth2/token, /logout) and
// RevokeToken; the `cloud` test in backend/tooling/staff-users checks the real one.

const AUTH_ORIGIN = `https://${devConfig.cognito.domain}`;
const USER_POOL_ORIGIN = "https://cognito-idp.us-east-1.amazonaws.com";
const CODE = "one-time-code";

export type FakeCognito = {
  readonly authorizeRequests: URL[];
  readonly tokenRequests: URLSearchParams[];
  readonly revokeRequests: Request[];
};

function encode(value: unknown): string {
  return Buffer.from(JSON.stringify(value)).toString("base64url");
}

export function fakeJwt(claims: Record<string, unknown>): string {
  const now = Math.floor(Date.now() / 1000);
  const payload = { iat: now, exp: now + 3600, origin_jti: "session-1", ...claims };
  return `${encode({ alg: "RS256", kid: "fake" })}.${encode(payload)}.c2lnbmF0dXJl`;
}

function page(heading: string, link: URL): string {
  const href = link.href.replaceAll("&", "&amp;");
  return `<!doctype html><title>${heading}</title><h1>${heading}</h1><a href="${href}">Continue</a>`;
}

// Who signs in: an Adjuster, or a developer login, which has no staff role.
const USERS = {
  adjuster: { "cognito:username": "ada", name: "Ada Adjuster", "cognito:groups": ["adjuster"] },
  developer: { "cognito:username": "dev", name: "Dee Developer", "cognito:groups": ["developer"] },
} as const;

// The deployed site's API, dev tools and WebSocket share its origin. Config takes only https and
// wss URLs, and the CSP's 'self' covers them on the page's own host and port.
function siteUrls(request: Request): { apiUrl: string; liveUrl: string; devToolsUrl: string } {
  const { host } = new URL(request.url());
  return {
    apiUrl: `https://${host}/api`,
    liveUrl: `wss://${host}/ws`,
    devToolsUrl: `https://${host}/dev-tools`,
  };
}

function serveConfig(
  browserPage: Page,
  { environment, hasDevTools }: { environment: "dev" | "prod"; hasDevTools: boolean },
): Promise<unknown> {
  return browserPage.route("**/config.json", (route) => {
    const { devToolsUrl, ...urls } = siteUrls(route.request());
    return route.fulfill({
      json: { ...devConfig, environment, ...urls, ...(hasDevTools ? { devToolsUrl } : {}) },
    });
  });
}

// Serves the config of a deployed environment, which selects the real sign-in,
// and answers for Cognito. Call it before the first `page.goto`.
export async function useFakeCognito(
  browserPage: Page,
  {
    environment = "dev",
    user = "adjuster",
    hasDevTools = true,
  }: {
    environment?: "dev" | "prod";
    user?: keyof typeof USERS;
    // Whether config.json says where the dev tools are.
    hasDevTools?: boolean;
  } = {},
): Promise<FakeCognito> {
  const seen: FakeCognito = { authorizeRequests: [], tokenRequests: [], revokeRequests: [] };

  await serveConfig(browserPage, { environment, hasDevTools });
  await browserPage.route(`${AUTH_ORIGIN}/oauth2/authorize?*`, (route) => {
    const url = new URL(route.request().url());
    seen.authorizeRequests.push(url);
    const back = new URL(url.searchParams.get("redirect_uri") ?? "");
    back.searchParams.set("code", CODE);
    back.searchParams.set("state", url.searchParams.get("state") ?? "");
    return route.fulfill({ contentType: "text/html", body: page("Managed login", back) });
  });
  await browserPage.route(`${AUTH_ORIGIN}/oauth2/token`, (route) => {
    seen.tokenRequests.push(new URLSearchParams(route.request().postData() ?? ""));
    return route.fulfill({
      headers: { "access-control-allow-origin": "*" },
      json: {
        id_token: fakeJwt(USERS[user]),
        access_token: fakeJwt({ sub: "user-1", username: USERS[user]["cognito:username"] }),
        refresh_token: "refresh-token",
        token_type: "Bearer",
        expires_in: 3600,
      },
    });
  });
  await browserPage.route(`${AUTH_ORIGIN}/logout?*`, (route) => {
    const back = new URL(new URL(route.request().url()).searchParams.get("logout_uri") ?? "");
    return route.fulfill({ contentType: "text/html", body: page("Signed out", back) });
  });
  await browserPage.route(`${USER_POOL_ORIGIN}/**`, (route) => {
    seen.revokeRequests.push(route.request());
    return route.fulfill({ headers: { "access-control-allow-origin": "*" }, json: {} });
  });
  return seen;
}

# Switching the signed-in Cognito user from a public browser app

Research for [#133](https://github.com/hslev/aip-c01-capstone/issues/133), part of map [#132](https://github.com/hslev/aip-c01-capstone/issues/132). Written 2026-12-29 against `main` at `7d7336e`, `aws-amplify` 6.22.3 (`@aws-amplify/auth` 6.22.0, `@aws-amplify/core` 6.19.3).

Nothing here was run against AWS or a browser. It is reading of AWS docs, installed Amplify source and repo code. See [Not verified](#not-verified).

## Short answer

1. The built-in way to switch is `signInWithRedirect({ options: { prompt: "LOGIN" } })`. Managed login asks for credentials again even though it remembers you. It needs no secret, but someone (or a password manager) types the persona's password.
2. `loginHint` can't be relied on to prefill the username: Amplify also sends `identity_provider=COGNITO`, and AWS documents the prefill only for requests without it.
3. One browser profile holds one signed-in user. Two users at once need separate profiles or a private window.
4. To switch with no password typing, a local tool that holds AWS credentials has to do the signing in. Then either it drives a real browser through managed login (no site code), or it hands the site a short-lived ID token (site code in the dev build). Neither puts a secret in the site's files.

## Words used

- **Managed login**: Cognito's own sign-in pages, on Cognito's domain.
- **Managed login session cookie**: a cookie on *Cognito's* domain, named `cognito`, that lets it sign you in again without a password.
- **Token cookies**: cookies on the *site's* domain, where Amplify keeps the ID, access and refresh tokens.

These are two separate "you are signed in" memories. Switching user has to deal with both.

## Current setup

- Web client: public (no secret), authorization code with PKCE, `explicit_auth_flows = ["ALLOW_REFRESH_TOKEN_AUTH"]`, ID and access tokens 1 hour, refresh token 1 day (`infra/stacks/foundation/sign_in.tf`). So the browser can only sign in through managed login.
- Machine client: no secret, `ADMIN_USER_PASSWORD_AUTH` only, which needs IAM credentials *and* the password (same file).
- The app keeps tokens in Amplify `CookieStorage` (`secure`, `sameSite: "strict"`, 1 day) and signs in with a bare `signInWithRedirect()` (`frontend/web/src/shared/auth/cognito-auth-api.ts`).
- The standard `tokens-in-memory` allows in-memory or Amplify cookie storage, never `localStorage` (`frontend/CODING_STANDARDS.md`).
- Test users' passwords are generated and kept in SSM SecureString parameters (`backend/tooling/staff-users/src/staff_users/cli.py`).
- The APIs only need the **ID token**. The WebSocket authorizer accepts the web and machine client audiences (`infra/stacks/claims-handling/live.tf`). The cloud tests call the REST API with a machine-client ID token (`backend/claims-handling/api/tests/claims_handling_api_tests/deployed_site.py`).

## Forcing a fresh sign-in

### `prompt`

[Authorize endpoint docs](https://docs.aws.amazon.com/cognito/latest/developerguide/authorization-endpoint.html). Managed login only (we use version 2), not the classic hosted UI.

| Value | Effect on local (Cognito) users |
| --- | --- |
| omitted | No password if the browser has a valid session cookie. |
| `login` | Must authenticate again. The existing session is not invalidated by showing the page; signing in again assigns a new session cookie. |
| `none` | Silent: returns a code, or `error=login_required`. |
| `select_account`, `consent` | No effect. Only forwarded to external identity providers. |

In Amplify (`AuthPrompt = 'NONE' | 'LOGIN' | 'CONSENT' | 'SELECT_ACCOUNT'`, `auth/src/types/inputs.ts`), from `providers/cognito/apis/signInWithRedirect.ts`:

- The value is lower-cased and added to `/oauth2/authorize`.
- Passing any `prompt` **skips** the "There is already a signed in user" check. Without it, calling `signInWithRedirect` while signed in throws.
- On return, the new tokens are stored and `LastAuthUser` points at the new user (`tokenProvider/TokenStore.ts`). The previous user's token cookies are **not** removed and their refresh token is **not** revoked; they are only ignored.
- If you abandon the sign-in page, you are still the previous user.

### `login_hint`

- AWS: managed login fills the username field "when you submit a `login_hint` parameter and no `idp_identifier` or `identity_provider` parameters" to `/oauth2/authorize` ([docs](https://docs.aws.amazon.com/cognito/latest/developerguide/authorization-endpoint.html)).
- Amplify has `options.loginHint`, but it defaults `identity_provider` to `COGNITO` and only drops it for `prompt: "NONE"` or an explicit external provider (`signInWithRedirect.ts`).
- So per the docs, the hint won't prefill in our flow. A workaround exists: `options.authSessionOpener` receives the finished URL and could delete `identity_provider` before navigating. It is a mobile-oriented hook used on web, so treat it as fragile.

## The session cookie and sign-out

- The managed login cookie is valid for **one hour** and token refresh does not renew it ([refresh tokens](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-refresh-token.html)). With *session tracking* (opt-in, off here) the reuse time can be set per app client from 0 (always ask) to 90 days; default 60 minutes ([sessions](https://docs.aws.amazon.com/cognito/latest/developerguide/managing-user-sessions.html)).
- Only visiting `/logout` clears it. Global sign-out does **not** ([refresh tokens](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-refresh-token.html)); token revocation acts on tokens, not the cookie ([revocation](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html)).
- Amplify's `signOut()` revokes the current user's refresh token, clears their token cookies, then navigates to `/logout?client_id&logout_uri` (`apis/signOut.ts`, `utils/oauth/oAuthSignOutRedirect.ts`). So after our "Sign out", the next sign-in asks for a password. The `/logout` step only happens if the session is marked as an OAuth sign-in (`handleOAuthSignOut.ts`): tokens injected by hand would skip it.
- Revoked ID tokens still pass plain signature-and-expiry checks ([revocation](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html)). Assume a leaked ID token works until it expires (1 hour).
- `/logout` can also go straight to the sign-in page (pass `redirect_uri`, `response_type`, `client_id` instead of `logout_uri`; [docs](https://docs.aws.amazon.com/cognito/latest/developerguide/logout-endpoint.html)). Amplify doesn't build that form, and `prompt=LOGIN` gives the same result more simply.

## Two users at once

**Why it doesn't work today:** cookies belong to the browser profile, not to a tab. Amplify's keys include one `...<clientId>.LastAuthUser` cookie per site, and every token read starts from it (`TokenStore.ts`).

| Where | Two users at once? |
| --- | --- |
| Two tabs or windows, same profile | No. Both use whoever signed in last. |
| Normal + private window | Yes (separate cookie jar). All private windows share one jar. |
| Two browser profiles, or two browsers | Yes. |

The same-profile case is worse than "no". `idToken()` reads the cookies on every call, but `CookieStorage` has no change listener (`core/src/storage/CookieStorage.ts`) and the app listens to no Amplify events. After switching in tab B, tab A still *shows* the old name and cached data while its next API call goes out **as the new user**. A Dev Tool that switches should say so, or other tabs should be reloaded.

Per-tab users would need a different token store: an in-memory `KeyValueStorage` (allowed by `tokens-in-memory`, lost on reload) or `sessionStorage` (per tab, survives reload, but the standard does not list it). The OAuth PKCE and state values stay in `localStorage` either way (`utils/signInWithRedirectStore.ts`), so two sign-ins started at the same moment would collide. The managed login cookie stays shared, so each switch still needs `prompt=LOGIN`.

**Cookie pile-up.** Because `prompt=LOGIN` leaves earlier users' cookies behind, each persona switched to without signing out adds a set of three tokens that is sent with every request to the site. CloudFront rejects requests over 32,768 bytes ([quotas](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/cloudfront-limits.html)). At an estimated 3 to 5 KB per user (not measured), a handful of personas could reach it. Signing out before switching avoids this.

## Getting in without typing a password

"Exposes" means what a thief gets and from where. None of these puts a secret in the site's public files.

| Way | How | Site change | Exposes |
| --- | --- | --- | --- |
| A. Password manager | Save the persona passwords in the browser; use `prompt=LOGIN`. | Button only | Passwords in the developer's password store. |
| B. Tool drives a browser | A local tool reads the password from SSM and fills managed login in its own browser profile per persona (Playwright). | None | Password stays on the developer's machine. The profile holds real tokens (1 day). |
| C. Tool hands over an ID token | Local tool calls `AdminInitiateAuth` on the machine client with the SSM password; the dev site accepts the ID token (paste box, or `#fragment` in the URL) into an in-memory persona `AuthApi`. | Dev-only code | A 1-hour bearer token in the clipboard or browser history. A fragment is not sent to the server ([RFC 3986 3.5](https://www.rfc-editor.org/rfc/rfc3986#section-3.5)). |
| D. Tool writes Amplify's cookies | As C, but the tool sets the token cookies. | None | As C. Depends on Amplify's private key names; refresh fails (machine tokens, web client). |
| E. Refreshable web-client tokens | Add `ADMIN_USER_PASSWORD_AUTH` to the web client so the tool gets tokens the app can refresh. | Infra + dev code | A 1-day refresh token in transit. Widens the web client. |
| F. Passkeys | Register a passkey per persona; managed login offers it instead of a password. | Infra (`ALLOW_USER_AUTH`, pool sign-in policy) | Nothing shared. Changes sign-in for every user of the pool. |
| G. Custom auth Lambda | A trigger that issues tokens without a password. | New Lambda | **Not recommended.** `InitiateAuth` is a public API, so a mistake lets anyone sign in as anyone. Managed login [doesn't support it](https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-managed-login.html). |

Notes:

- B already works in the repo: `frontend/web/e2e-cloud/analyst.spec.ts` signs a test user in through the real pages.
- C: hand over the ID token only. The machine client sets no refresh token lifetime, so any refresh token it returns would get Cognito's [30-day default](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-refresh-token.html).
- C: the site's CSP (`frontend/web/security-headers.json`, `connect-src`) blocks fetching from a `localhost` helper, and `Cross-Origin-Opener-Policy: same-origin` cuts `window.opener` messaging from another origin. Hence paste or fragment.
- C: the APIs still verify the token, so the input grants nothing a token doesn't already grant. A crafted link could, though, silently switch a developer to someone else's identity, so prefer paste, or confirm before accepting.
- F: passkeys need a plan above Lite ([docs](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-authentication-flow-methods.html)); we are on Essentials. Admin-created users aren't prompted to register and must sign in another way first, then visit `/passkeys/add`. Email one-time codes are no use for the `@example.com` test users.
- `AdminInitiateAuth` has no "sign in as this user" flow that skips proof: the flows are password, SRP, choice-based, custom or refresh token ([API](https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_AdminInitiateAuth.html)). Holding AWS credentials still suffices, because they can set a password ([`AdminSetUserPassword`](https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_AdminSetUserPassword.html)).

## Implications for the map

- Cheapest switch with real enforcement: a dev-only button calling `signInWithRedirect({ options: { prompt: "LOGIN" } })`, ideally after `signOut()` to avoid cookie pile-up (which needs the app to remember, across the reload, that it should start a sign-in).
- One-click switching needs C. Two personas side by side needs no code: use browser profiles (by hand or B).

## Not verified

- That `login_hint` really does not prefill when `identity_provider=COGNITO` is sent. This is read from the docs' wording, not tried.
- That signing in as a *different* user under `prompt=login` replaces the session cookie cleanly. The docs only say a user who signs in again gets a new cookie.
- Token cookie sizes, and so how many personas hit the CloudFront limit.
- That the REST API's Cognito authorizer accepts any app client of the pool in general. The evidence is the repo's cloud tests (read, not run); the API Gateway page read here says nothing about audience.
- Whether the machine client's `AdminInitiateAuth` returns a refresh token, and what could redeem it.
- Passkey behaviour with our prefix domain, including how managed login picks between several personas' passkeys.
- Amplify's public docs for external providers do not mention `prompt` or `loginHint` ([page](https://docs.amplify.aws/react/build-a-backend/auth/concepts/external-identity-providers/)); the Amplify claims above rest on source.
- Private-window and profile isolation is general browser behaviour; no primary source was fetched for it.

## Amplify source paths

`auth/...` and `providers/...` paths are under `node_modules/@aws-amplify/auth/src/`, `core/...` under `node_modules/@aws-amplify/core/src/`, at the versions above ([amplify-js](https://github.com/aws-amplify/amplify-js)).

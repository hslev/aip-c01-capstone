# frontend/

TypeScript SPA for staff (`web/`), served by CloudFront under a strict CSP; one bun workspace, one `bun.lock`.

- Before writing TS: `CODING_STANDARDS.md` beside this file (tool rules, then review-only rules).
- Versions live only in the root `package.json` `workspaces.catalog`; packages use `"catalog:"`. `bun add` refuses releases younger than 7 days, so pick an older version.
- `web/src/` has one folder per context (`claims/`, `portfolio/`) whose `index.ts` is its interface; shadcn components go in `shared/ui/` via the mise-pinned `shadcn` CLI.
- `api-client/` holds the generated API clients and contract types. Only a context's `api` layer imports it; it parses every response with the generated Zod schemas, never casts. Everything above `api` sees parsed, typed data.
- New package: `version` in its `package.json` = the root `VERSION`; copy `web/`'s `mise.toml` task pattern (every gate depends on `:install`) and extend `tsconfig.base.json` with its own `@/*` path.
- Tests: colocated `*.test.tsx` under `bun test` (happy-dom), rendered with `web/test/render.tsx` inside the feature's api provider with its fake (e.g. `createFakeClaimsApi`), never `mock.module`. A feature's server data flows `api/` (its api type, provider via `@/shared/api`'s `createApiContext`, fake) → `hooks/` (TanStack Query) → `ui/`. Journeys in `web/e2e/` import `test` from `./fixtures` (CSP + axe). Model text renders only through `@/shared/model-output`. `src/zod-setup.ts` stays `main.tsx`'s first import.

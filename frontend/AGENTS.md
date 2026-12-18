# frontend/

TypeScript SPA for staff (`web/`), served by CloudFront under a strict CSP; one bun workspace, one `bun.lock`.

- Before writing TS: `CODING_STANDARDS.md` > TypeScript (tool rules) and Review-only rules > TypeScript.
- Versions live only in the root `package.json` `workspaces.catalog`; packages use `"catalog:"`. `bun add` refuses releases younger than 7 days, so pick an older version.
- `web/src/` has one folder per context (`claims/`, `portfolio/`) whose `index.ts` is its interface; shadcn components go in `shared/ui/` via the mise-pinned `shadcn` CLI.
- `api-client/` holds the generated API clients and contract types. Only a context's `api` layer imports it; it parses every response with the generated Zod schemas, never casts. Everything above `api` sees parsed, typed data.
- New package: copy `web/`'s `mise.toml` task pattern (every gate depends on `:install`) and extend `tsconfig.base.json` with its own `@/*` path.

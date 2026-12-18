# Repo structure: by language, with a package per deployable inside each context

The repo is split by language first (`backend/`, `frontend/`, central `infra/`), and every backend package sits at exactly `backend/<group>/<package>`, where a group is a bounded context (`claims-handling`, `portfolio-analytics`) or a non-context group (`shared`, `tooling`). Each context has a `core` package (`domain`, `application`, `adapters`) and one deployable package per distinct dependency set, so each Lambda zip holds only its own dependency closure. The fixed depth lets uv members, mise `config_roots` and test paths each use one glob (`backend/*/*`), so adding a context, deployable or tool never edits a glob. Decided in [#30](https://github.com/hslev/aws-learning-journey/issues/30) as "shape D", after prototyping three others.

## Rules

- One deployable package per distinct dependency set, not one per Lambda.
- `backend/shared/` holds only `platform` (import name `capstone_platform`, because `platform` shadows the standard library) and `contracts`. No shared kernel.
- Deployables sit in an import-linter layer above their context's `core`, as independent siblings, and never import `<ctx>.domain` directly.

## Considered Options

- **A, by language with one package per context:** one zip per context carries every dependency, so small task Lambdas ship the agent's dependencies.
- **B, by context (each context owns its backend, frontend and infra):** conflicts with the central `infra/` from #36, can't colocate the frontend, and a context's `infra/` has no graph edge to its service for `--affected`.
- **C, apps/packages:** moves entrypoints out of the context, so the layers contract loses `exhaustive`; app packages are shallow; mixed-language folders need uv exclude lists.

## Consequences

- `mise run --affected` treats files outside every manifest (e.g. `infra/`) as touching every project, so the root aggregate is named `check` (not `test`) and does not reach package tasks through `depends`; CI runs `mise run --affected //...:check`.
- Each new deployable must be added by hand to import-linter's `root_packages` and to the deployables layer.

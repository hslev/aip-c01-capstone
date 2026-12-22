# AIP-C01 capstone

AWS AIP-C01 capstone: a generative-AI flood-claims system with two bounded contexts, Claims Handling and Portfolio Analytics.

## Shape

- `backend/<group>/<package>`: Python, one uv workspace; groups are the contexts plus `shared` and `tooling`.
- `frontend/<package>`: TypeScript, one bun workspace.
- `infra/`: OpenTofu `stacks/` and flat `modules/`.
- `docs/`: ADRs (`docs/adr/`), per-context glossaries and ADRs (`docs/contexts/<ctx>/`); ADR format: `.agents/skills/domain-modeling/ADR-FORMAT.md`.
- mise pins every tool and runs every task; prek runs the fast subset on commit.

## Commands

- `mise run --affected //...:check`: every offline gate for your change. Flags go before the task pattern.
- `mise run check`: every offline gate in the repo.
- A gate fails and you think the rule is wrong? Each gate has a planted fixture in `backend/tooling/repo-checks/planted/`; change rule and fixture together.

## Before you

- write or review code: read the root `CODING_STANDARDS.md` (map + cross-cutting rules), then `<area>/CODING_STANDARDS.md` for each area you touch.
- name a domain concept (class, test, issue title): read `GLOSSARY-MAP.md`, then the context's `GLOSSARY.md`.
- file, triage or close an issue: read `docs/agents/issue-tracker.md` and `docs/agents/triage-labels.md`.
- explore an unfamiliar area: read `docs/agents/domain.md`.
- set up an environment, or change a workflow, Floci or the bootstrap wiring: read `DEVS.md`; it must keep describing every workflow (`//:check-onboarding-docs`).

## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues for `hslev/aip-c01-capstone` (via the `gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-label vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Multi-context: a root `GLOSSARY-MAP.md` points to per-context `GLOSSARY.md` files. See `docs/agents/domain.md`.

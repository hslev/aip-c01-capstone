# ADR Format

Every ADR is one Markdown file with a skill-like header, then a body from one of three templates. `mise run check-adrs` (in `check` and prek) fails on any header or section this page requires.

## Where it goes

- **System-wide** decisions (`type` is `repo`, `backend`, `frontend` or `infra`): flat `docs/adr/`.
- **Context** decisions (`type: context`): flat `docs/contexts/<context>/adr/`, created with its first ADR.
- Files are `NNNN-<slug>.md`, numbered per folder: scan the folder for the highest number and add one. `docs/adr/` and each context folder count separately, so always cross-link by full path (`docs/adr/0003-...md`), never by bare number.

## Header

```yaml
---
name: no-vpc-aurora-through-the-data-api-only
description: Read before adding a VPC, NAT, or any Aurora access path other than the Data API.
type: infra
kind: choice
scope: [infra/stacks/*, backend/*/*]
---
```

- **`name`**: the filename without `NNNN-` and `.md`.
- **`description`**: one line saying *when to read it*, like a skill's description. Agents scan headers, not bodies.
- **`type`**: the area the decision governs, from the repo's shape: `repo` (spans the repo), `backend`, `frontend`, `infra`, or `context` (one bounded context). A decision that crosses areas keeps its main area here and lists the others in `scope`.
- **`kind`**: which template the body follows: `choice`, `rule` or `shape` (below).
- **`scope`**: path globs, relative to the repo root, that the decision governs; each must match at least one path. `/code-review` loads every ADR whose `scope` matches a changed file.

## Templates

Pick the kind by what was decided. Each template names its required sections; the others are optional and only appear when they add something.

- **`choice`**: picking one technology or approach over real alternatives (OpenTelemetry over X-Ray; no VPC). Template: [adr-templates/choice.md](./adr-templates/choice.md).
- **`rule`**: a policy the code must keep following (the error-category hierarchy; Guardrails on model calls). Template: [adr-templates/rule.md](./adr-templates/rule.md).
- **`shape`**: structure and boundaries (the repo layout; how contexts integrate). Template: [adr-templates/shape.md](./adr-templates/shape.md).

## Rules live in the standards

An ADR's `## Rules` section lists rule IDs from the `CODING_STANDARDS.md` files, one per bullet (`` - `core-layers` ``), never their text. Add or change the rule in the area's `CODING_STANDARDS.md` first, with a *Why* line that links back to the ADR by full path. The standards stay the one copy of each rule; the ADR keeps the reasoning. `check-adrs` fails on an ID no standards file defines.

## When a decision changes

The code says _what_ the app does, and stays the source of truth for it. An ADR adds _why_. When the code moves on from an ADR, write a new ADR for the new decision, list the old approach in its Considered Options ("we did this, and dropped it, because..."), and delete the old ADR. Git keeps it. Also delete any ADR that fails the bar below.

## When to offer an ADR

All three of these must be true:

1. **Hard to reverse**: the cost of changing your mind later is meaningful
2. **Surprising without context**: a future reader will look at the code and wonder "why on earth did they do it this way?"
3. **The result of a real trade-off**: there were genuine alternatives and you picked one for specific reasons

If a decision is easy to reverse, skip it: you'll just reverse it. If it's not surprising, nobody will wonder why. If there was no real alternative, there's nothing to record beyond "we did the obvious thing."

### What qualifies

- **Architectural shape.** "We're using a monorepo." "The write model is event-sourced, the read model is projected into Postgres."
- **Integration patterns between contexts.** "Ordering and Billing communicate via domain events, not synchronous HTTP."
- **Technology choices that carry lock-in.** Database, message bus, auth provider, deployment target. Not every library: just the ones that would take a quarter to swap out.
- **Boundary and scope decisions.** "Customer data is owned by the Customer context; other contexts reference it by ID only." The explicit no-s are as valuable as the yes-s.
- **Deliberate deviations from the obvious path.** "We're using manual SQL instead of an ORM because X." Anything where a reasonable reader would assume the opposite. These stop the next engineer from "fixing" something that was deliberate.
- **Constraints not visible in the code.** "We can't use AWS because of compliance requirements." "Response times must be under 200ms because of the partner API contract."
- **Rejected alternatives when the rejection is non-obvious.** If you considered GraphQL and picked REST for subtle reasons, record it; otherwise someone will suggest GraphQL again in six months.

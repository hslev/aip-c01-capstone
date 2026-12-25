# Glossary Map

## Contexts

- [Claims Handling](./docs/contexts/claims-handling/GLOSSARY.md): works residential flood Claims from submitted documents to approved settlement
- [Portfolio Analytics](./docs/contexts/portfolio-analytics/GLOSSARY.md): answers plain-language questions about the claims portfolio within each user's Entitlement

## Relationships

- **Claims Handling → Portfolio Analytics**: Claims Handling publishes each Settled Claim; Portfolio Analytics consumes it as a Loss Record alongside historical NFIP records. One-way; Analytics never changes a Claim.
- **Shared language**: Region, and the staff roles (Adjuster, Claims Supervisor, Analyst, Admin), mean the same in both contexts.

## Tooling terms

Developer tooling, not domain language: they stay out of both context glossaries, and may name tests and code anywhere.

- **Dev Panel**: the developer-only sheet behind a bottom-right button, enabled by the runtime config's environment (never in prod).
- **Dev Tool**: one section of the **Dev Panel**, plugged in through its contract.
- **Dev Settings**: a **Dev Tool**'s per-browser state, kept in localStorage across reloads.
- **Golden Set**: the committed synthetic documents that evals are scored on, each with its **Source Record**, made by claimgen from fixed anchors and a fixed seed.
- **Source Record**: claimgen's ground truth for one synthetic **Proof of Loss**: the true value of every field, which fields carry PII and of what kind, and any defect injected on purpose.
- **Eval Run**: one collect pass of the **Golden Set** over the deployed dev stack, recorded and then scored. A *smoke* run takes nine documents, a *full* run all of them.
- **Baseline**: the reviewed score of a passing full **Eval Run**, which later runs are gated against.

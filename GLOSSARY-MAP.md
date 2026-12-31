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
- **Persona**: a ready-made staff identity (one role, one Region) that a developer uses the app as, chosen in a **Dev Tool**.
- **Developer login**: a sign-in with no staff role that may switch to a **Persona**: in deployed `dev` a member of the `developer` Cognito group, in `local` a fake. Never in `prod`.
- **Golden Set**: the committed cases that evals are scored on, each with its expected result: synthetic documents, each with its **Source Record**, made by claimgen from fixed anchors and a fixed seed, and questions about the Policy, each with its answer and the clauses a search must find, written by hand.
- **Source Record**: claimgen's ground truth for one synthetic **Proof of Loss**: the true value of every field, which fields carry PII and of what kind, and any defect injected on purpose.
- **Eval Run**: one collect pass of a **Golden Set**, or of one suite's part of it, recorded and then scored. The Proof of Loss suite runs through the deployed dev stack; the Policy search suite runs the branch's code against deployed services. A *smoke* run takes a few cases, a *full* run all of them.
- **Baseline**: the reviewed score of a passing full **Eval Run**, which later runs of the same suite are gated against.

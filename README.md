# AIP-C01 capstone: flood claims with generative AI

A generative-AI system for residential flood insurance claims, built on AWS. Staff upload a Claimant's documents. The system extracts what they say, drafts a Settlement Recommendation for a human to approve, and lets staff ask plain-language questions about the whole claims portfolio.

It is the capstone project for the AWS Certified Generative AI Developer – Professional exam (AIP-C01): a place to practise, end to end, what the exam covers. That includes model calls on Amazon Bedrock, agents, Guardrails, retrieval, evaluation, cost control and observability. All claims and documents are synthetic; the historical records are FEMA's public, redacted NFIP data ([DATA_SOURCES.md](DATA_SOURCES.md)).

## Status

A learning project under active development. The real status lives in the [issues](https://github.com/hslev/aip-c01-capstone/issues) and [milestones](https://github.com/hslev/aip-c01-capstone/milestones).

## Two bounded contexts

- **Claims Handling** works a Claim from the documents a Claimant submits, through extraction and human review, to an approved settlement. An agent drafts the Settlement Recommendation. Adjusters settle up to their Settlement Authority, and Claims Supervisors approve anything above it. Language: [glossary](docs/contexts/claims-handling/GLOSSARY.md).
- **Portfolio Analytics** answers plain-language questions about the claims portfolio with charts, only within what each staff member is entitled to see. It reads Settled Claims alongside historical NFIP records, and never changes a Claim. Language: [glossary](docs/contexts/portfolio-analytics/GLOSSARY.md).

How the two relate is in the [glossary map](GLOSSARY-MAP.md).

```mermaid
flowchart LR
    staff(["Staff: Adjuster, Claims Supervisor, Analyst, Admin"])
    web["Web app (React SPA)"]
    docs[/"Claimant documents"/]
    nfip[/"Historical NFIP records"/]

    subgraph ch["Claims Handling"]
        direction TB
        chs["Lambda, Step Functions, Strands agent on Bedrock + Guardrails, Aurora (Data API)"]
    end

    subgraph pa["Portfolio Analytics"]
        direction TB
        pas["Lambda, text-to-SQL on Bedrock, run under user-scoped Lake Formation credentials"]
    end

    staff --> web
    web --> ch
    web --> pa
    docs --> ch
    ch -- "Settled Claim (event)" --> pa
    nfip --> pa
```

The design decisions behind this picture are recorded as [ADRs](docs/adr/). For example, [no VPC, with Aurora only through the Data API](docs/adr/0005-no-vpc-aurora-through-the-data-api-only.md) is a choice driven by the $30/month budget.

## Repository layout

```text
.
├── .agents/                    agent skills, installed by dotagents from agents.toml
├── .github/                    CI workflows, Dependabot, the main-branch and release-tag rulesets
├── backend/                    Python, one uv workspace; every package at backend/<group>/<package>
│   ├── claims-handling/        context: core (domain, application, adapters) + deployables
│   ├── portfolio-analytics/    context, same shape
│   ├── shared/                 platform (capstone_platform) and published contracts
│   └── tooling/                repo-checks, cost-guard, staff-users, persona-tokens, macie-checks, evals, claimgen
├── docs/
│   ├── adr/                    repo-wide architecture decisions
│   ├── agents/                 how agents use the issue tracker, labels and domain docs
│   └── contexts/               per-context glossaries (and context ADRs)
├── frontend/                   TypeScript, one bun workspace
│   ├── api-client/             generated Zod clients for the backend API
│   └── web/                    the React SPA
├── infra/                      OpenTofu
│   ├── modules/                flat, reusable modules
│   ├── policies/               OPA direction rules and the IAM validator config
│   ├── scripts/                lint, test and validation helpers, the bootstrap runbook
│   └── stacks/                 deployable roots, starting with bootstrap
├── AGENTS.md                   instructions for coding agents (CLAUDE.md links to it)
├── CODING_STANDARDS.md         the rules every change is held to, by ID
├── DATA_SOURCES.md             outside data: citations, disclaimers and where the copies are
├── DEVS.md                     onboarding for human developers: setup and pipelines
├── GLOSSARY-MAP.md             the two contexts and how their language relates
├── LICENSE                     MIT
├── mise.toml                   pins every tool and defines every task
└── VERSION                     the one repo version, copied into every package manifest
```

## Where to go next

- **Working on the code:** [DEVS.md](DEVS.md) covers how to set up your machine and how the pipelines work.
- **Coding agents:** [AGENTS.md](AGENTS.md).
- **The rules:** [CODING_STANDARDS.md](CODING_STANDARDS.md) and the [ADRs](docs/adr/).

## License

[MIT](LICENSE) for the code. The NFIP data comes from FEMA under its own terms: [DATA_SOURCES.md](DATA_SOURCES.md).

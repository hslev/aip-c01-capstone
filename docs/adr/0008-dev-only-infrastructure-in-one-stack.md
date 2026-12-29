---
name: dev-only-infrastructure-in-one-stack
description: Read before adding a dev-only service or resource, or before creating the prod environment.
type: infra
kind: rule
scope: [infra/stacks/*]
---

# Dev-only infrastructure lives in one stack that refuses prod

## Context

The Dev Panel needs AWS resources that must never exist in `prod`, first of all a service that hands out Persona tokens. The APIs never learn about Personas, because switching gets a real token instead of asking them to act as someone else. Switching each resource on per environment works until one switch is forgotten.

## Decision

Everything that may exist only in `dev` lives in the `dev-tools` stack. Its `environment` variable accepts only `dev`, permanently, and a `tofu test` expects a `prod` plan to be refused. The other stacks accept only `dev` because `prod` doesn't exist yet; this one is not to be extended with them.

## Rules

- `dev-only-in-dev-tools`

## Considered Options

- **A per-resource switch in `foundation` or `web`:** no new stack, but one forgotten switch reaches `prod`.

## Consequences

- `web` reads the stack's contract, so a `prod` deploy of `web` stops until `web` gets a switch and `dev-tools` is left out of that deploy.

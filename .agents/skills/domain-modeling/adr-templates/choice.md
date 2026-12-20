---
name: <slug>
description: Read before <the change this decision constrains>.
type: <repo|backend|frontend|infra|context>
kind: choice
scope: [<glob>, <glob>]
---

# <Short title of the decision: what we picked, over what>

## Context

<1-3 sentences: the forces, constraints and facts that made this a real choice. Link the issue that decided it.>

## Decision

<What we picked, and the few concrete commitments it brings.>

## Considered Options

<!-- Required. -->
- **<Option>:** <why it lost>.

## Consequences

<!-- Optional: only non-obvious downstream effects. -->
- <effect>

## Revisit when

<!-- Required: the trigger that should reopen this choice, and the fallback it would move to. -->
- <observable trigger> → <what we would switch to>.

---
name: <slug>
description: Read before <the code this policy governs>.
type: <repo|backend|frontend|infra|context>
kind: rule
scope: [<glob>, <glob>]
---

# <Short title of the policy>

## Context

<1-3 sentences: what goes wrong without the policy, and why the obvious approach doesn't fit. Link the issue that decided it.>

## Decision

<The policy in prose: the model behind the rules (a hierarchy, a mapping, a switch). Don't restate the rules one by one.>

## Rules

<!-- Required: rule IDs from the CODING_STANDARDS.md files, one per bullet, no rule text. Each rule's *Why* links back here. -->
- `<rule-id>`

## Considered Options

<!-- Optional: only when the rejected alternatives are worth remembering. -->
- **<Option>:** <why it lost>.

## Consequences

<!-- Optional: only non-obvious downstream effects. -->
- <effect>

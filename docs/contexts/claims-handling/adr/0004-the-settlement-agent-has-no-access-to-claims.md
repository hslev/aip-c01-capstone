---
name: the-settlement-agent-has-no-access-to-claims
description: Read before giving the settlement agent a tool, a right or a user's token, or before changing who may assume its role.
type: context
kind: choice
scope: [backend/claims-handling/*, infra/stacks/claims-handling, infra/modules/agent-gateway]
---

# The settlement agent has no access to Claims

## Context

The settlement agent reads text that an Adjuster types or pastes, and pasted text can carry instructions meant for the model. Whatever the agent may reach, such text may reach too. Decided in [#157](https://github.com/hslev/aip-c01-capstone/issues/157) and [#158](https://github.com/hslev/aip-c01-capstone/issues/158), started in [#176](https://github.com/hslev/aip-c01-capstone/issues/176).

## Decision

- The agent gets the facts of one Claim as its input. It has no right to the database, no tool that reads a Claim and no user's token.
- Its role may call its own AgentCore Gateway and nothing else that holds data. A later right, such as calling the model, must not lead to a Claim.
- Cedar, on the Gateway, denies every call that no policy permits. The one policy permits the agent's role to call `search_policy`, so a tool added later stays closed to the agent until someone allows it.
- A workflow starts the agent with IAM and saves its answer. The agent saves nothing itself.
- **Open: does Cedar treat an assumed session of the role like the deployed agent?** AWS documents that Cedar sees the role without the session's name. The `cloud` tests in `test_agent_gateway_cloud.py` check that any session of the role gets in and another role doesn't. Replace this line with the result.

## Considered Options

- **Pass the Adjuster's token through to the Gateway:** Cedar could then check the user, but the only shared tool searches public text, and the token expires after an hour.
- **A background task inside AgentCore that saves its own answer:** the agent would need database rights.

## Consequences

- Evals and `cloud` tests can work as the agent by assuming its role, because it leads to no Claim.
- The Gateway hides why a tool failed, so the agent can't tell an outage of the search from a lasting fault. The Lambda's own log can.

## Revisit when

- A tool has to show different things to different Adjusters → pass the user's identity to the Gateway, and let Cedar check it.

## Rules

- `eval-roles-reach-no-claim`

---
name: no-vpc-aurora-through-the-data-api-only
description: Read before adding a VPC, NAT, VPC endpoint, or any Aurora access path other than the Data API.
type: infra
kind: choice
scope: [infra/stacks/*, backend/*/*]
---

# No VPC; Aurora only through the Data API

## Context

The capstone runs under a $30/month AWS budget, with a kill switch at 100 % of actual spend. Putting Lambdas and agents in a VPC means they need a NAT Gateway (or a set of interface VPC endpoints) to reach Bedrock, S3, Step Functions and the rest. A NAT Gateway alone costs about a full month's budget, and interface endpoints are billed per AZ per hour. Aurora PostgreSQL still has to stay private. Aurora's Data API lets callers run SQL over HTTPS with IAM and the RDS-managed secret, with no network path into the cluster. Without the budget context, a serverless app with a database and no VPC looks like an oversight. Decided in [#32](https://github.com/hslev/aws-learning-journey/issues/32).

## Decision

- No VPC for Lambdas or agents.
- Aurora has no public endpoint. It is reachable only through the Data API, authorised by IAM and the RDS-managed master secret (`manage_master_user_password`).
- Secrets Manager holds one more database login, for Bedrock: a user that can only reach the `policy_kb` schema, because the master login can read every Claim. The Policy's search and ingestion functions use it too, because both wake Aurora. The migrator makes its password; OpenTofu makes only the empty secret.
- No code opens a direct PostgreSQL connection to Aurora. Repositories are Data API adapters.

## Considered Options

- **VPC with a NAT Gateway:** the standard pattern, but its fixed hourly charge breaks the budget.
- **VPC with interface endpoints only:** cheaper than a NAT Gateway, but still an hourly cost per AZ for each service, and every new service needs another endpoint.
- **Public Aurora endpoint with security groups:** rejected outright, because the database would be on the internet.

## Consequences

- No fixed networking cost, and Aurora can auto-pause when idle, which the kill switch relies on.
- Data API limits apply (result-size and request limits, no long-lived connections or session state), and socket-based drivers such as `psycopg` are off the table.
- IAM replaces network isolation: least-privilege roles on `rds-data` and on the two secrets are the control that matters.

## Revisit when

- A service we need can only run inside a VPC, or a Data API limit blocks a real query → reopen this ADR with that service's networking cost (interface endpoints first, a NAT Gateway last) against the budget.

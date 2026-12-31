---
name: settlement-records-are-json-documents
description: Read before adding a table or column for the settlement sheet, a Settlement Recommendation or a Proposed Settlement, or before changing the shape of one that is stored.
type: context
kind: choice
scope: [backend/claims-handling/core/src/claims_handling/adapters/postgres/*]
---

# Settlement records are JSON documents

## Context

A **Settlement Recommendation**, its run and the Proposed Settlement are written once and always read whole. Each one also needs an exact copy of the sheet of **Damaged Items** and **Settlement Facts** it was based on, because the sheet can change afterwards. Decided in [#162](https://github.com/hslev/aip-c01-capstone/issues/162).

## Decision

- The contents of a settlement record are stored whole, as `jsonb`. The first is the sheet: `items` and `facts` in `settlement_sheets`.
- An ordinary column exists only for what the database checks or searches: keys, the revision, times.
- The core turns the JSON into domain types on every read, by the same rules as input from the page.

## Considered Options

- **One row per item, clause and decision**, as the **Review** has one row per field: several more tables, and a copy of a sheet would mean copying rows, for queries that nobody runs on single items.

## Consequences

- Our code, not the database, checks each item.
- An old record must stay readable after its shape changes. A new field needs a default for the records without it, and a renamed one needs a migration.

## Revisit when

- A report has to query single items regularly → give the items their own table.

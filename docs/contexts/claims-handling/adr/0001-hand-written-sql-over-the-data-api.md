---
name: hand-written-sql-over-the-data-api
description: Read before adding an ORM or query builder, changing the Claims Handling schema, or changing how migrations reach Aurora.
type: context
kind: choice
scope: [backend/claims-handling/*, backend/shared/platform, infra/stacks/claims-handling]
---

# Hand-written SQL over the Data API; Atlas writes migrations but doesn't apply them

## Context

`docs/adr/0005-no-vpc-aurora-through-the-data-api-only.md` leaves one way into Aurora: the Data API, over HTTPS. Every mainstream Python ORM and every migration tool expects a PostgreSQL socket instead. The schema still has to be reviewed, versioned and in place before the code that needs it. Decided in [#103](https://github.com/hslev/aip-c01-capstone/issues/103).

## Decision

- Repositories run named queries, plain SQL kept in `.sql` files, through `capstone_platform.data_api`. It handles typed parameters, transactions, rows and error mapping, and knows no table. There is no ORM and no query builder.
- One `schema.sql` describes the whole schema. Atlas compares it with the migrations and writes the next one, signed in `atlas.sum`.
- Atlas never applies a migration, because it needs a TCP connection. `capstone_platform.migrations` applies them over the Data API, one transaction per file, and refuses a file that changed after it was signed or applied.
- That runner lives in a migrator Lambda, which `tofu apply` invokes when `atlas.sum` changes, before it updates any code that uses the database. A migration only adds within a release, because the old code keeps running until the new code is out.

## Considered Options

- **SQLAlchemy (ORM or Core):** its only Data API dialect, `sqlalchemy-aurora-data-api`, has had no release since 2023-12.
- **Piccolo:** needs `asyncpg`, a socket driver, and brings its own migrations.
- **Atlas's own `migrate apply`, or any ORM over a socket:** needs a path into a VPC, so breaking the system ADR above. A NAT instance costs about $7 a month, and an open connection can stop Aurora from pausing, up to about $44 more.
- **Hand-written migration files:** nothing would prove that they add up to the schema we think we have.

## Consequences

- To every Python gate a query is only a string, so an `integration` gate prepares each one against the migrated schema.
- Going back means a new migration that undoes the old one. There are no down migrations.
- A deploy wakes a paused cluster, so the migrator waits for it.

## Revisit when

- An ORM or query builder ships a maintained Data API driver, or the no-VPC decision falls → let that tool own the queries, and Atlas apply its own migrations.

# Claims Handling

Works residential flood Claims from submitted documents, through extraction and human review, to an approved settlement; publishes each Settled Claim for Portfolio Analytics.

- Before naming anything: `docs/contexts/claims-handling/GLOSSARY.md`. Context decisions: `docs/contexts/claims-handling/adr/` (flat).
- `core/` holds the `claims_handling` package (`domain` → `application` → `adapters`). Handlers and composition roots go in deployable packages beside it, one per distinct dependency set, so heavy agent dependencies stay out of small task Lambdas' zips.
- Tests: `<package>/tests/<import_name>_tests/`, through module interfaces only; a test of an internal seam sits inside the module (`_internal/test_*.py`).
- Events to Portfolio Analytics go through `backend/shared/contracts`, never by importing the other context.
- `pipeline/` holds the Step Functions and migrator Lambdas; `api/` the REST API: a route in `app.py`, its models in `contracts.claims_handling.api`, then `mise run gen` (OpenAPI document, web client; the gateway reads the document too).
- Database: change `adapters/postgres/schema.sql`, let Atlas write the migration, put each statement in a named query file; never edit an applied migration (`docs/contexts/claims-handling/adr/0001-*`).
- The Proof of Loss pipeline: an upload to the intake bucket's `claims/` prefix starts `infra/stacks/claims-handling/state_machines/proof-of-loss.asl.json`, which calls one Lambda per step in `pipeline/`. State holds ids and object keys, never field values; a step raises only ADR 0003 categories, which the state machine's retriers name (`check-state-machines`).
- The fields of a Proof of Loss are defined once, in the domain. The Bedrock Data Automation blueprint is generated from that: `mise run gen`, never by hand.
- The Policy: `PolicyText` returns a Clause by its printed path. Its clauses are generated from the eCFR XML in `core/policy/` (`mise run gen`); unnumbered paragraphs are placed by hand in `adapters/policy/ecfr.py`, passage topics in `domain/policy_passage.py`.
- The Policy search: `PolicySearch` in `adapters/knowledge_base/`, called by `pipeline/`'s `search_policy`; `index_policy` fills the index on a deploy when `adapters/policy/passages.json` changed. Its schema `policy_kb` comes from a hand-written migration that Atlas doesn't watch (`docs/contexts/claims-handling/adr/0003-*`).
- No emulator has Bedrock Data Automation: tests put a stand-in behind its endpoint setting that writes the files in `core/tests/bda_recorded/`.
- Every way of opening a Claim builds an `Opening`; its `OpeningKey` (opener + `Idempotency-Key`, hashed) is unique in `claims`, so `Claims.open` returns the same Claim to a repeat. The API's DynamoDB record only answers sooner.
- Logs hold only allowlisted fields (`LOG_FIELDS` in `claims_handling.adapters`); messages are fixed templates without values.
- A read or write of a Claim by id takes the caller and checks the assignee in SQL; "not yours" and "not there" are the same `NotFound`.

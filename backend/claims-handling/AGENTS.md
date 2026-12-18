# Claims Handling

Works residential flood Claims from submitted documents, through extraction and human review, to an approved settlement; publishes each Settled Claim for Portfolio Analytics.

- Before naming anything: `docs/contexts/claims-handling/GLOSSARY.md`. Context decisions: `docs/contexts/claims-handling/adr/` (flat; create it with the first one).
- `core/` holds the `claims_handling` package (`domain` → `application` → `adapters`). Handlers and composition roots go in deployable packages beside it, one per distinct dependency set, so heavy agent dependencies stay out of small task Lambdas' zips.
- Tests: `<package>/tests/<import_name>_tests/`, through module interfaces only; a test of an internal seam sits inside the module (`_internal/test_*.py`).
- Events to Portfolio Analytics go through `backend/shared/contracts`, never by importing the other context.

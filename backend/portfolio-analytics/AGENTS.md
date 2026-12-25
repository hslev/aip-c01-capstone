# Portfolio Analytics

Answers plain-language questions about the claims portfolio within each user's Entitlement; consumes each Settled Claim from Claims Handling as a Loss Record, alongside historical NFIP records.

- Before naming anything: `docs/contexts/portfolio-analytics/GLOSSARY.md`. Context decisions: `docs/contexts/portfolio-analytics/adr/` (flat; create it with the first one).
- `core/` holds the `portfolio_analytics` package (`domain` → `application` → `adapters`). Handlers and composition roots go in deployable packages beside it, one per distinct dependency set, so heavy query/agent dependencies stay out of small Lambdas' zips.
- `admin/` is a local CLI above `core`, never deployed: it loads the pinned NFIP history into Athena (`mise run nfip:*`, steps in `DEVS.md`). OpenTofu owns the buckets, workgroup and databases; the CLI owns every table, in SQL. The data's citation and terms: root `DATA_SOURCES.md`.
- Tests: `<package>/tests/<import_name>_tests/`, through module interfaces only; a test of an internal seam sits inside the module (`_internal/test_*.py`).
- Settled Claims arrive as `backend/shared/contracts` events; read them there, never by importing Claims Handling. Analytics never changes a Claim.

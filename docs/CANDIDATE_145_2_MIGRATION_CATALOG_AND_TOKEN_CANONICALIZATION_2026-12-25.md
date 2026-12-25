# Candidate145.2 — Migration catalog and canonical ZIP preview tokens — 2026-12-25

## Scope

This follow-up carries the reviewed Candidate145 migration-history guard onto the Candidate145.1 OCR worker line and applies canonical Base64URL decoding to signed ZIP preview tokens. It does not merge supplier CSV feature code or migration 044.

## Controls

- Reject duplicate or malformed three-digit migration sequences before applying SQL.
- Reject source trees that omit an already-applied migration filename.
- Reject a pending lower-numbered migration when a higher sequence is already applied; require a separately reviewed forward-only migration instead.
- Keep PostgreSQL driver imports lazy so catalog policy tests run without psycopg installed.
- Reject non-canonical Base64URL aliases in ZIP preview token payload/signature components.
- Exclude SQLite databases and `-journal`, `-wal`, `-shm` sidecars from release manifests.

## Integration boundary

PR #157 supplier CSV migration 044 remains a separate feature line. The OCR line includes migration 045. On a fresh integrated install, reconcile and review the 044-before-045 branch order before deployment. If 045 has already been applied without 044, the guard intentionally blocks backfilling 044; prepare a reviewed forward-only migration rather than renumbering or rewriting applied migrations.

## Validation

Exact-head CI and PostgreSQL migration rehearsal are required before merging. Existing production databases must be backed up and their `schema_migrations` history inspected before any upgrade.

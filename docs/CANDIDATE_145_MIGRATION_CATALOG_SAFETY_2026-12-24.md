# Candidate145 — PostgreSQL Migration Catalog Safety — 2026-12-24

## Root cause
The migration runner compared checksums only for migration filenames currently present in the source tree. If an already-applied migration file was renamed or removed, the corresponding row remained in `schema_migrations` but was not checked. A renamed replacement could then be applied as a new migration and collide with existing tables. A second file using the same three-digit sequence could also make migration order ambiguous.

## Implemented
- Added `validate_migration_catalog()` to check filenames and stable three-digit sequence uniqueness before any schema mutation.
- The runner now reads the applied migration catalog and rejects any applied filename missing from the current source tree.
- Existing checksum verification remains in place for every applied file that is still present.
- PostgreSQL driver imports are delayed until an actual database upgrade, allowing the catalog policy to be unit-tested without a local PostgreSQL driver.
- Added four regression tests: sorted catalog, missing/renamed applied migration, duplicate sequence, and malformed filename.

## Why this matters to Candidate144
Candidate144 consolidates the unmerged PR #159 draft migration `045_document_extraction_provenance_queue.sql` and the separate local Worker preview migration `046_document_extraction_ledger.sql` into one canonical `045_document_extraction_ledger.sql`. If a database ever recorded the earlier 045 filename, the updated runner will now stop before applying a renamed replacement, rather than silently ignoring the old migration record.

This is a prevention guard, not a conversion migration. It does not migrate data from the earlier one-table design. If the old 045 was applied to a durable database, restore that exact historical migration file and prepare a separately reviewed, forward-only migration with backup and data mapping. Do not replace an applied migration.

## Verification and release boundary
- Four migration catalog regression tests pass locally.
- Candidate144 focused API/extraction/worker tests and traceability validation pass locally.
- PostgreSQL migration execution, Docker worker build/runtime, exact-head CI, and production database conversion are not included in this PR's claimed evidence.
- The PR is intended for review as a standalone guard; it does not claim production readiness or complete Candidate144 Worker integration.

# Candidate 117 — versioned draft metadata editing

Date: 2026-12-21  
Project: `Holding_Smart_Project_v0.9.1`  
Base: Candidate 116, commit `369000abc48ba7b8a486cb1c1ef3216e6a124523`  
Branch: `feature/candidate-117-draft-metadata-template-preflight-2026-12-21`

## Goal and scope

Add a controlled way to correct contract master metadata while a contract is still an active, unapproved draft. This candidate does not change the contract number, does not permit editing a submitted/approved/archived record, and does not change historical version snapshots. Legal text editing remains in the existing create-version workflow.

## Behavior

- `PATCH /api/contracts/{contract_id}/draft-metadata?company_id=...` accepts a partial set of metadata fields plus `expected_current_version`.
- The caller must have at least the existing `specialist` permission for the selected company. The role model is unchanged (`user`, `specialist`, `manager`, `senior_manager`).
- SQLite serializes the operation with `BEGIN IMMEDIATE`; PostgreSQL locks the contract row using `SELECT ... FOR UPDATE`.
- The update rejects a stale expected version, an empty patch, unknown fields, invalid currency/date ranges, explicit `null` for non-nullable metadata fields, and any non-draft/archived contract.
- Each successful edit inserts a new immutable `contract_versions` row, copies the previous version's legal body exactly, stores a metadata snapshot, increments `current_version`, clears `approved_version`, and keeps status `draft`.
- Audit records field names and version numbers only; it deliberately does not copy counterparty, amount, notes or legal text into audit details.
- `Idempotency-Key` protects retries and concurrent submissions. Reusing the same key with changed content returns conflict.
- The dashboard offers the edit action for active drafts only. After success it refreshes the contract register, version history, documents, signatures and archive readiness; related forms are synchronized to the new version context.

## Metadata snapshot migration

- SQLite adds `contract_versions.metadata_snapshot_json` as an additive runtime schema upgrade.
- PostgreSQL uses migration `040_contract_version_metadata_snapshot.sql`.
- SQLite upgrades backfill only each existing contract's current version from its current master row. Older historical versions remain unknown (`{}`), because the previous schema did not keep historic metadata snapshots. PostgreSQL adds the column with `{}` default but deliberately performs no migration-time data backfill: `contracts` and `contract_versions` enforce `FORCE ROW LEVEL SECURITY`, so a tenant-less schema migration must not bypass or weaken tenant isolation. The first new version after migration captures the authoritative current metadata. No historic value is inferred.
- New contract versions created through direct registration, published templates, contract requests, amendments, ordinary body revision and draft metadata edits now record metadata snapshots.

## Test evidence so far

Local tests executed in this working tree:

- `tests/test_contract_draft_metadata.py`: **6 passed** (SQLite/API, metadata snapshots, body-copy semantics, idempotency replay and mismatch, stale version, non-draft block, validation, authorization/tenant scope and concurrency).
- Final focused contracts/workflow/amendment/request/dashboard/template-creation group after the UI changes: **96 passed in 25.09s**.
- `python -m compileall -q app migrations tests`: passed.
- `node --check app/static/app.js` and `node --check app/static/contract_assignments.js`: passed.
- SHA-256 source manifest: **183 file records verified**.
- Migration review confirmed that PostgreSQL uses `FORCE ROW LEVEL SECURITY`; therefore migration 040 adds the column only and performs no tenant-less backfill.
- PostgreSQL-specific test coverage has been added to `tests/test_postgres_contract_version_idempotency.py`; it verifies row-lock/idempotent concurrency, metadata snapshots and replay after a lifecycle transition. It has **not** yet run locally; PostgreSQL 16 CI is required.

A full Candidate 117 CI run has not yet been completed at the time this note is written. No merge or Go-Live claim is made.

## Remaining checks

1. Run the full Linux/SQLite suite and Windows suite in GitHub Actions.
2. Run PostgreSQL 16 migration 040 and the new concurrency/snapshot test.
3. Review the migration SQL and all contract-version insertion paths.
4. Review the UI flow in Chromium and verify refresh of version-bound panels.
5. Update the source manifest and inspect the built release artifacts after CI.

The template placeholder required/optional preflight (`DOC-001`) is intentionally separate in this candidate; no blank placeholder is newly treated as required without an approved business rule.

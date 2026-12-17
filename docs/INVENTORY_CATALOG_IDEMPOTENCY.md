# Inventory Catalog Mutation Idempotency — Candidate 110

## Purpose
Candidate 110 closes retry-safety gaps in inventory master-data writes. A browser retry after a timeout or interrupted response must not create a second warehouse, stock item, or unit conversion, nor apply an earlier active/inactive change over a newer decision.

## Covered endpoints

| Endpoint | Operation | Replay status |
| --- | --- | --- |
| `POST /api/commercial/stock-items` | `commercial.stock-item.create` | 201 |
| `PATCH /api/commercial/stock-items/{stock_item_id}` | `commercial.stock-item.update` | 200 |
| `POST /api/commercial/stock-items/{stock_item_id}/units` | `commercial.stock-item.unit.create` | 201 |
| `POST /api/commercial/warehouses` | `commercial.warehouse.create` | 201 |

## API contract
`Idempotency-Key` is optional and retains the shared 16–128 character validation and seven-day retention. The fingerprint includes the company and all meaningful payload fields; resource IDs from path parameters are included for resource-bound mutations. A same-key/same-payload retry returns the saved status/body and `Idempotency-Replayed: true`. Reusing the key with a different payload returns HTTP 409. Authorization is still checked on every request before replay.

The reservation, domain write, audit event and stored response are committed in the same database transaction. A replay does not repeat the audit write. A no-op stock-item update is stored as a successful response without emitting an update audit event. Warehouse replay happens before default-warehouse selection logic, so a delayed retry cannot revert a later default-warehouse choice.

## Browser behavior
The stock-item form, stock-item active toggle, unit conversion form and warehouse form use a scoped key stored in per-tab `sessionStorage` (with an in-memory fallback). Controls are disabled while a request is in flight. The key is cleared only after a successful response; on error/ambiguous response it remains available for a same-payload retry. The key scope separates company, record, and intended operation.

## Changed files
- `app/commercial.py`
- `app/static/app.js`
- `tests/test_commercial.py`
- `tests/test_commercial_ui_async_forms.py`
- `tests/test_postgres_commercial_inventory_idempotency.py`
- `.github/workflows/ci.yml` (register PostgreSQL concurrency test)
- `README.md`
- `MANIFEST.sha256`

## Verification performed in the local candidate snapshot
- `python -m compileall -q app tests` — passed.
- `node --check app/static/app.js` and `node --check app/static/contract_assignments.js` — passed.
- Focused application regression set: **74 passed, 2 skipped** in 19.38 seconds.
- Skip 1: the commercial browser E2E file is gated for the dedicated Playwright browser job.
- Skip 2: the PostgreSQL stock-unit integration test is gated on `DATABASE_URL`; this local runtime has no PostgreSQL integration URL and does not have the `psycopg` package.
- Release manifest: **173 files**, strict SHA-256 verification passed with zero mismatches.
- A new PostgreSQL 16 concurrency test for stock-item and warehouse creation was added to the explicit PostgreSQL integration command in `.github/workflows/ci.yml`. It was compiled but not executed locally.

The 74 passing tests comprise the commercial API/UI tests and selected supplier lifecycle, authentication, audit, database, security-header and stock-unit idempotency regressions. This is not a full repository test-suite pass, and no remote CI result is claimed.

## Non-claims / deployment boundary
Candidate 110 is a source candidate, not an integrated release. The local runtime did not provide PostgreSQL/`psycopg`, Docker, GitHub remote execution, or a dedicated browser runner; therefore remote CI, PostgreSQL runtime concurrency, real-browser E2E, Windows portable build, production deployment, and Go-Live acceptance are not claimed. The application still requires the project-level security/UAT/DR/load gates documented in the project checkpoint.

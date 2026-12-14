# Candidate 091 — retry-safe purchase-order award and creation in the dashboard

Date: 2026-12-14

## Verified gap

The backend `POST /api/commercial/purchase-orders` already used transaction-scoped `Idempotency-Key` and its commercial API regression test verified replay of the same purchase order/award decision, plus HTTP 409 for changed PO number or award rationale. The dashboard form that selects a winning supplier quotation and creates the purchase order did not send the key and allowed overlapping submissions.

This is a sensitive multi-entity write: server-side creation of the purchase order, RFQ award transition, immutable award rationale and audit event occur atomically. A lost HTTP response must not lead to a duplicate command.

## Implementation

- Key scoped by company and normalized purchase-order number.
- SHA-256 fingerprint over normalized company, PO number, winning quotation ID and award rationale.
- Pending key persisted in `sessionStorage` and replayed after reload for the same logical command.
- Key rotation when company, PO number, selected quotation or award rationale changes.
- Send `Idempotency-Key` with purchase-order create POST.
- Clear only the matching key after success or definitive HTTP 409; retain on network/timeout/5xx uncertainty.
- Prevent concurrent submits and re-enable the button in `finally`.
- Explicit `type="submit"` on the form button.

## Tests

- Node helper regression: key format, trimmed identity normalization, same-request reuse, reload persistence, company/PO isolation, changed quotation/rationale rotation, invalid persisted-key repair and scoped clear.
- Dashboard regression: header wiring, form submit type, duplicate-submit guard, success/409 cleanup and uncertain retry preservation.
- Existing backend commercial regression continues to validate transactional replay, immutable award rationale, award state transition and changed-payload conflict.

## Validation results

GitHub Actions run `49271278805` completed **SUCCESS** on candidate code head `0b1c6bee669452d10d6355157dfccff677aeb903`:

- Linux test suite: **229 passed, 37 skipped, 1 warning**.
- Windows SQLite suite: **229 passed, 37 skipped, 1 warning**.
- PostgreSQL 16 integration: **SUCCESS**.
- Docker application and PostgreSQL maintenance image builds: **SUCCESS**.
- Docker Compose PostgreSQL runtime smoke: **SUCCESS**; application database role confirmed as `holding_app`.
- Windows launcher and standalone Portable EXE smoke outside source checkout: **SUCCESS**.
- Source manifest: **162/162 files verified**; extracted source archive manifest also verified 162 files.
- Windows Portable package SHA-256: `43620b3e21bb1a7b9a903ed48930e9506ffc374de48e000be79b312b30f2e71a`.
- Test suites report the existing Starlette/httpx deprecation warning. PyInstaller reports the optional missing `psycopg_binary._uuid` hidden import; standalone EXE smoke passed.

## Release boundary

PR #105 remains OPEN / UNMERGED and is stacked on Candidate 090 / PR #104. It must be reviewed and merged in dependency order. Organizational GO-LIVE remains NO-GO pending independent security review, production identity/TLS/secrets, audit retention, backup/DR, 500+ user load/soak, browser E2E, UAT and operations readiness.

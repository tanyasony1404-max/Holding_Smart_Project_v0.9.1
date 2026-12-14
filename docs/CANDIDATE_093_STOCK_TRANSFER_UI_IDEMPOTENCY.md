# Candidate 093 — retry-safe stock transfer creation in the dashboard

Date: 2026-12-14

## Verified gap

The backend `POST /api/commercial/stock-transfers` already accepts transaction-scoped `Idempotency-Key` and the commercial regression verifies exact replay, changed-payload conflict and unchanged inventory balances. The stock transfer dashboard form did not send the key and did not prevent concurrent submissions. A transfer is an atomic inventory mutation, so a committed command with a lost response must not be retried with a newly generated key.

## Implementation

- Key scoped by company and normalized transfer number.
- SHA-256 fingerprint includes normalized company, transfer number, source/destination warehouses, notes and ordered inventory item/quantity lines.
- Pending key stored in `sessionStorage` and reused after reload for the same exact request.
- Rotate key when any transfer field, warehouse or item line changes.
- Send `Idempotency-Key` with the transfer POST.
- Clear only the matching scope after success or definitive HTTP 409; retain through network/timeout/5xx uncertainty.
- Disable duplicate submit while in flight and restore the control in `finally`.

## Tests

- Node helper regression: identity normalization, reuse, reload persistence, company/transfer scope isolation, warehouse/item line changes, invalid stored-key repair and scoped clearing.
- Dashboard regression: key/header wiring, concurrent-submit protection and uncertain retry preservation.
- Existing API regression remains authoritative for exact replay, payload mismatch and exactly-once stock ledger movement.

## Scope boundary

No inventory calculation, stock availability, warehouse ownership, transfer uniqueness, database schema, authorization, inventory ledger or audit behavior changed.

## Validation results

GitHub Actions run `49273200364` completed **SUCCESS** on candidate code head `34a8a19296fb1a9957f1878686a981e52c9db9dc`:

- Linux test suite: **233 passed, 37 skipped, 1 warning**.
- Windows SQLite test suite: **233 passed, 37 skipped, 1 warning**.
- PostgreSQL 16 integration: **SUCCESS**.
- Docker application and PostgreSQL maintenance image builds: **SUCCESS**.
- Docker Compose PostgreSQL runtime smoke: **SUCCESS**; application connected with runtime role `holding_app`.
- Windows launcher and standalone Portable EXE smoke outside the source checkout: **SUCCESS**; local SQLite initialization, authenticated health and dashboard/API routes were verified.
- Source SHA-256 manifest: **164/164 files verified**; extracted source archive also verified 164 files.
- Windows Portable archive SHA-256: `a0faea928539d0d927648ab0baef20cfbf6845d430847a0394edc05744a090e0`.
- CI artifact IDs: source bundle `16742104665`, source manifest `16743571807`, Windows Portable `16743961152`; expiry 2027-01-13.
- Test suite reports the existing Starlette/httpx deprecation warning. PyInstaller reports the optional missing `psycopg_binary._uuid` hidden import; Portable EXE smoke nevertheless passed.

## Release boundary

PR #107 remains OPEN / UNMERGED and is stacked on Candidate 092 / PR #106. It must be reviewed and merged in dependency order. Organizational GO-LIVE remains NO-GO pending independent security, production identity/TLS/secrets, audit retention, backup/DR rehearsal, 500+ user load/soak, browser E2E, UAT and operational ownership.

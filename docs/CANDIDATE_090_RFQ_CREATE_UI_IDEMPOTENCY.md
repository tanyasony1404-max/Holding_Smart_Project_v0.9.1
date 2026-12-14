# Candidate 090 — retry-safe RFQ creation in the dashboard

Date: 2026-12-14

## Verified gap

The backend `POST /api/commercial/rfqs` already supports transaction-scoped `Idempotency-Key`. Its server-side regression test verifies replay of the same RFQ including its invitation set and rejects a changed body. The RFQ creation dashboard form did not send the header and did not block overlapping submissions. A committed RFQ with a lost HTTP response could leave the user tempted to submit the same procurement request again.

## Implementation

- Add a browser-side pending key scoped to company ID and RFQ number.
- SHA-256 fingerprint the full RFQ create payload; canonicalize the supplier invitation set as a sorted numeric set to match server semantics.
- Persist the pending key in `sessionStorage` so identical requests can safely replay after reload.
- Isolate company/RFQ-number scopes; rotate the key when other RFQ fields change.
- Send `Idempotency-Key` on the RFQ POST.
- Clear the exact pending scope after success or definitive HTTP 409 only; preserve it on network/timeout/5xx uncertainty.
- Prevent concurrent submits and restore the form button in `finally`.
- Set the form button explicitly to `type="submit"`.

## Tests added

- Node helper regression: key format, same request replay, canonical supplier invitation set, company/RFQ number separation, reload, payload rotation, invalid stored-key repair, scoped clear.
- Dashboard regression: form submit type, idempotency header, in-flight duplicate guard and uncertain retry preservation.
- Existing commercial API regression remains authoritative for backend replay, invitation set canonicalization, changed payload conflict and single RFQ creation.

## Validation results

GitHub Actions run `49268512421` completed **SUCCESS** on application code head `4a02568e9e8cc3d58760b63af58cd4fc99f8fff5`:

- Linux test suite: **227 passed, 37 skipped, 1 warning**.
- Windows SQLite test suite: **227 passed, 37 skipped, 1 warning**.
- PostgreSQL 16 integration: **SUCCESS**.
- Docker application and PostgreSQL maintenance image builds: **SUCCESS**.
- Docker Compose PostgreSQL runtime smoke: **SUCCESS**; the application connected as the restricted runtime role `holding_app`.
- Windows launcher and standalone Portable EXE smoke outside the source checkout: **SUCCESS**; SQLite initialization, authenticated health endpoint, dashboard HTML and API routes were verified.
- Source SHA-256 manifest: **161/161 files verified**; extracted source archive manifest also verified 161 files.
- Windows Portable package SHA-256: `805bb8b20c0c30a784494db3886476518b9af460f31a221731a0481272c9167a`.
- CI artifacts: source bundle `16742595168`, source manifest `16742321256`, Windows Portable `16741524235`; expire on 2027-01-13.
- Local targeted tests also passed: `tests/test_dashboard.py -k rfq_create` (**2 passed**) and the existing commercial RFQ idempotency regression (**1 passed**).
- Test runs report the existing Starlette/httpx deprecation warning. PyInstaller reports an optional missing `psycopg_binary._uuid` hidden import; Portable EXE smoke nevertheless passed.

## Release boundary

This candidate is stacked on Candidate 089 / PR #102 and must follow parent review/merge order. Organizational GO-LIVE remains NO-GO pending independent security, identity, backup/DR, 500+ user load/soak, browser E2E, UAT and operational gates.

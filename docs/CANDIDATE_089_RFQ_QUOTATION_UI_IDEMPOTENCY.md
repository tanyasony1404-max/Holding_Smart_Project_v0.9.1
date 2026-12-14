# Candidate 089 — retry-safe supplier quotation submission in the dashboard

Date: 2026-12-14

## Verified gap

The API route `POST /api/commercial/rfqs/{rfq_id}/quotations` already supports transaction-scoped `Idempotency-Key` and the commercial test suite covers replay after the RFQ closes plus changed-payload conflict. The dashboard quotation form did not send the header and did not prevent overlapping submissions. A committed quotation whose HTTP response was lost could therefore lead the user to retry without the stable request key.

## Implementation

- Add browser-side idempotency keys scoped by company, RFQ and invited supplier.
- Fingerprint the RFQ ID and exact normalized quotation JSON payload using SHA-256.
- Persist the pending key in `sessionStorage`; reuse it after reload for an identical submission.
- Rotate the key if any quotation field changes; isolate other companies, RFQs and suppliers.
- Send `Idempotency-Key` with the quotation POST.
- Clear only the exact pending scope after a successful response or a definitive HTTP 409; preserve the key through transport uncertainty, timeouts and 5xx responses.
- Disable the quotation submit button while the request is in flight and restore it in `finally`.
- Existing invitation eligibility, RFQ open/deadline controls, server-side authorization, quotation uniqueness, financial inputs and audit behavior remain authoritative and unchanged.

## Tests added

- Node helper behavior: stable reuse, company/RFQ/supplier isolation, payload fingerprint rotation, reload persistence and single-scope clearing.
- Dashboard static regression: explicit submit button, header wiring, duplicate-submit guard, 409-only conflict clearing and `finally` re-enable.
- Existing API replay regression in `tests/test_commercial.py` remains the server-side source of truth.

## Validation results

GitHub Actions run `49255453024` completed **SUCCESS** on exact candidate code head `a937506ed015dd12b969c8dffb936a892d7443ef`:

- Linux test suite: **225 passed, 37 skipped, 1 warning**.
- Windows SQLite test suite: **225 passed, 37 skipped, 1 warning**.
- PostgreSQL 16 integration: **SUCCESS**.
- Docker application and PostgreSQL maintenance image builds: **SUCCESS**.
- Docker Compose PostgreSQL runtime smoke: **SUCCESS**; the application connected as the restricted runtime role `holding_app`.
- Windows launcher and standalone portable EXE smoke outside the source checkout: **SUCCESS**; SQLite initialization, authenticated health, dashboard HTML and API routes were verified.
- Source SHA-256 manifest: **160/160 files verified**; extracted source archive manifest also verified 160 files.
- Windows Portable archive SHA-256 (from the Windows CI job): `a3823a85cf31c37d85a9fdd95b33e6ff71ada76389940b8e9a98cb7d11692baf`.
- GitHub Actions artifacts: source bundle `16735861038`, source manifest `16735122817`, Windows Portable `16736175808`; expire on 2027-01-13.
- Test suites report the existing Starlette/httpx deprecation warning. PyInstaller reports an optional missing `psycopg_binary._uuid` hidden import; the standalone EXE smoke nevertheless passed.

## Release boundary

## Release boundary

This candidate is stacked on Candidate 088 / PR #101. It must not merge ahead of its parent chain or without independent review. Organizational GO-LIVE remains NO-GO pending the existing security, identity, backup/DR, 500+ user load/soak, browser E2E, UAT and operational gates.

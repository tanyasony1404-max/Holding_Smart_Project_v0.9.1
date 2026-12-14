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

## Scope boundary

No RFQ authorization, company ownership, supplier eligibility, due date validation, invitation rules, database schema, audit fields or RFQ lifecycle behavior changed.

## Validation status

GitHub Actions on the exact candidate head is required: Linux/SQLite, PostgreSQL 16 integration and Windows portable smoke.

## Release boundary

This candidate is stacked on Candidate 089 / PR #102 and must follow parent review/merge order. Organizational GO-LIVE remains NO-GO pending independent security, identity, backup/DR, 500+ user load/soak, browser E2E, UAT and operational gates.

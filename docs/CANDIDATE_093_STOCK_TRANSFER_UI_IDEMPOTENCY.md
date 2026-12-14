# Candidate 093 — retry-safe stock transfer creation in the dashboard

Date: 2026-12-14

## Verified gap

The backend `POST /api/commercial/stock-transfers` already accepts transaction-scoped `Idempotency-Key` and the commercial regression verifies exact replay, changed-payload conflict and unchanged inventory balances. The stock transfer dashboard form did not send the key and did not prevent concurrent submissions. A transfer is an atomic inventory mutation, so a committed command with a lost response must not be replayed with a newly minted key.

## Implementation

- Key scoped by company and normalized transfer number.
- SHA-256 fingerprint includes normalized company, transfer number, source/destination warehouses, notes and ordered inventory line IDs/quantities.
- Persist pending key in `sessionStorage`; reuse after reload for the same exact payload.
- Rotate key when any transfer detail or line changes.
- Send `Idempotency-Key` with the transfer POST.
- Clear only the matching scope after success or definitive HTTP 409; retain through network/timeout/5xx uncertainty.
- Disable duplicate submit while in flight; restore in `finally`.

## Tests

- Node helper covers identity normalization, same-request replay, reload persistence, company/transfer scope isolation, warehouse and item-line changes, invalid persisted-key repair and scoped clearing.
- Dashboard regression covers header wiring, concurrent-submit guard and uncertain retry behavior.
- Existing API regression remains authoritative for transfer replay, payload mismatch and exactly-once inventory movements.

## Scope boundary

No inventory calculation, stock availability, warehouse ownership, transfer uniqueness, database schema, authorization, inventory ledger or audit behavior changed.

## Validation status

Require Linux, PostgreSQL 16 integration and Windows portable smoke on the exact candidate head.

## Release boundary

Candidate 093 is stacked on Candidate 092 / PR #106 and must follow parent review/merge order. Organizational GO-LIVE remains NO-GO pending independent security, identity, backup/DR, 500+ user load/soak, browser E2E, UAT and operational readiness.

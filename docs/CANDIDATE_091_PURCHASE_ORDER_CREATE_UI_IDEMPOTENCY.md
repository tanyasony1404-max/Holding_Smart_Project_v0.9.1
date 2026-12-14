# Candidate 091 — retry-safe purchase-order award and creation in the dashboard

Date: 2026-12-14

## Verified gap

The backend `POST /api/commercial/purchase-orders` already uses transaction-scoped `Idempotency-Key` and its commercial API regression test verifies replay of the same purchase order/award decision, plus HTTP 409 when the same key is reused with a changed PO number or award rationale. The dashboard form that selects a winning supplier quotation and creates the draft purchase order did not send the key and allowed overlapping submissions.

This is a sensitive multi-entity write: the server creates the purchase order, changes the RFQ to awarded, stores the immutable award rationale and audit event atomically. A lost response must not prompt duplicate award commands.

## Implementation

- Key scoped by company and normalized purchase-order number.
- SHA-256 fingerprint over the exact normalized request: company, PO number, selected quotation ID and award rationale.
- Pending key persisted in `sessionStorage` and replayed after reload for the same logical command.
- Key rotation on changes to quotation selection, award rationale, company or PO identity.
- Send `Idempotency-Key` with purchase-order create POST.
- Clear only the matching scope on success or definitive HTTP 409; retain on network/timeout/5xx uncertainty.
- Block overlapping submissions and release the submit control in `finally`.
- Explicit `type="submit"` on the form button.

## Tests

- Node helper: key format, trim normalization, reload persistence, company/PO isolation, selected-quotation/rationale fingerprint rotation, invalid persisted-key repair and scoped clearing.
- Dashboard regression: idempotency header, form submit type, concurrency guard, success/409 cleanup and uncertain retry preservation.
- Existing backend commercial regression continues to validate transactional replay, immutable award reason, state transition and changed-payload conflict.

## Scope boundary

No backend authorization, quotation eligibility, award selection, database schema, order totals, audit fields, RFQ lifecycle or purchase-order lifecycle rules changed.

## Validation status

Require Linux, PostgreSQL 16 integration and Windows portable smoke on the exact PR head.

## Release boundary

Candidate 091 is stacked on Candidate 090 / PR #104 and must follow parent review/merge order. Organizational GO-LIVE remains NO-GO pending independent security, identity, backup/DR, 500+ user load/soak, browser E2E, UAT and operational gates.

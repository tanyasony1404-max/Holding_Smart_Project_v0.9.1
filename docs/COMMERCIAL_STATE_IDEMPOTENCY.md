# Commercial state-change idempotency

Candidate 109 adds retry-safe handling to three commercial operations whose result can be uncertain after a browser timeout, lost response, refresh or duplicate click.

## Covered API operations

| Operation | Endpoint | Idempotency operation scope |
| --- | --- | --- |
| Supplier profile/status edit | `PATCH /api/commercial/suppliers/{supplier_id}` | `commercial.supplier.update` |
| Close RFQ | `POST /api/commercial/rfqs/{rfq_id}/close` | `commercial.rfq.close` |
| Cancel RFQ | `POST /api/commercial/rfqs/{rfq_id}/cancel` | `commercial.rfq.cancel` |
| Receipt quality disposition | `PATCH /api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/items/{receipt_item_id}/quality` | `commercial.receipt.quality.update` |

The optional `Idempotency-Key` header accepts the shared 16–128 character format. Fingerprints include the company, exact resource IDs, command target and normalized field values. The authenticated actor and company are also part of the shared idempotency table key.

## Transaction and replay contract

- Same actor, company, operation, key and payload returns the original response with `Idempotency-Replayed: true`.
- Reusing a key for changed values, a different RFQ, or another receipt item returns HTTP 409 without applying a second mutation.
- The replay lookup happens before mutable lifecycle guards. A retry of an already-committed RFQ close/cancel, supplier edit or quality disposition can therefore recover its original response even after later state changes.
- The domain change, append-only audit event and stored HTTP response share one database transaction.
- Supplier no-op edits also save their response for retry but do not create a duplicate audit event.
- SQLite reserves the writer before lifecycle reads. PostgreSQL uses the transaction-scoped idempotency row and the existing purchase-order/receipt-item row locks; the quality handler retains the established receipt-item-then-warehouse lock order.
- Browser state-change controls keep pending keys in per-tab `sessionStorage`, disable the clicked button during the request, and clear the key only after a successful response. A timeout or network error preserves the key for retry.

No schema migration was added. The existing idempotency table and shared helper, including its seven-day retention policy, are reused. Authorization thresholds and same-company scoping are unchanged: supplier edits and quality disposition require specialist or higher; RFQ close/cancel require manager or higher. No notification service or stock reclassification exception is introduced.

## Verification

SQLite regression coverage checks supplier update replay, changed-payload conflict, replay after a later inactive-state change, no duplicate audit; RFQ close/cancel replay and cross-resource key conflict; and concurrent receipt-quality retry with one audit event, changed-payload conflict, and late replay after a later accepted disposition.

PostgreSQL 16 integration coverage exercises concurrent supplier update, RFQ close and receipt-quality update through the authenticated runtime API, then verifies replay headers, changed-payload conflict and audit event counts.

Browser regression tests check resource-scoped pending keys, preservation on failure, success-only clearing and disabled controls. The PostgreSQL integration test requires the CI PostgreSQL 16 service and is not established by local SQLite test results alone.

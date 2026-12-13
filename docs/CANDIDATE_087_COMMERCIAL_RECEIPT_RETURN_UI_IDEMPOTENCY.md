# Candidate 087 — purchase receipt and supplier return UI idempotency

Date: 2026-12-13

## Verified gap

The commercial API already accepts `Idempotency-Key` for:
- `POST /api/commercial/purchase-orders/{order_id}/receipts`
- `POST /api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/returns`

The dashboard forms did not send either key. These operations affect purchase receipt balances, returned quantities, stock and audit records. A successful commit followed by a lost response could therefore be retried by the user without a stable client key.

## Implementation

- Added a shared per-tab key manager for receipt and return submissions. Keys are scoped by company/order (and receipt for returns) and fingerprint the exact JSON request using SHA-256.
- Preserve the pending key through page reload and uncertain transport/5xx failures.
- Clear only the active operation key after a definitive HTTP 409, allowing a corrected request or a retry after the business precondition changes.
- Disable the submitting form button while the request is in flight.
- Retain the existing server-side idempotency implementation, company authorization, item/amount validation, quality gate, quantity limits, warehouse locks and audit rules unchanged.

## Tests

- API regression creates one order, records a full receipt, replays the original request, rejects a changed payload with the same key, updates quality, records a return and replays it after state changes.
- Verifies one receipt row, one return row and one audit event for each successful write.
- Node browser-helper test checks stable reuse, isolated scopes, payload fingerprint rotation, sessionStorage reload and single-scope clearing.
- Dashboard static regression checks both forms send Idempotency-Key, clear only on 409 and re-enable submit controls.

## Validation results

GitHub Actions run `49129880441` completed SUCCESS on commit `6431d78ecb9f68f507b1c0d6800f70cae9137c98`:

- Linux: 221 passed, 37 skipped, 1 warning.
- Windows SQLite: 221 passed, 37 skipped, 1 warning.
- PostgreSQL 16 integration: SUCCESS.
- Docker application and PostgreSQL maintenance image builds: SUCCESS.
- Windows launcher and standalone portable EXE smoke: SUCCESS.
- Source Manifest: 158/158 verified; Windows Portable Manifest: 1,510/1,510 verified, no missing entries or hash mismatches.
- Source ZIP SHA-256: `0dce2d07ffeffd6895f82fd8ea9371fb34a8283c3b8f6d9914ec4a6754d06a89`.
- Windows Portable ZIP SHA-256: `fa49cf7c2595073b9f6f2aa918c477ff2e7098cadc4635fd4c014a39b407506e`.
- Release bundle ZIP SHA-256: `ed1064d80bb0dc9f7b06665f721031d5732c6fd0c0464ef7e0993fcbdbd8b4aa`.

## Release boundary

This is a dashboard resilience enhancement. It does not change commercial calculations or any database schema. Candidate 087 is stacked on Candidate 086 and requires all CI jobs and independent review before merge.

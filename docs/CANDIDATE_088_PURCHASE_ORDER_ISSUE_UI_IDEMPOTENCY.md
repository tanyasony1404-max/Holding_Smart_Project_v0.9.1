# Candidate 088 — retry-safe purchase-order issue action in the dashboard

Date: 2026-12-14

## Verified gap

The backend `POST /api/commercial/purchase-orders/{order_id}/issue` already supports transaction-scoped `Idempotency-Key` values and has an API replay regression test. The Persian dashboard issue form did not send the key and also allowed repeated submissions while the request was in flight. A lost response after the database commit could therefore leave the user unsure whether the order was issued and encourage a duplicate command.

## Scope and implementation

- Add a browser-side pending-key helper scoped by normalized company ID and purchase-order ID.
- Fingerprint the same company/order identity used by the backend issue fingerprint and persist the generated key in `sessionStorage` so an uncertain request can be replayed after a page reload.
- Reuse the key for the same company/order, while isolating other orders and companies.
- Send `Idempotency-Key` with the issue POST.
- Clear the exact pending key after a successful response or a definitive HTTP 409; preserve it for network errors, timeouts and other uncertain outcomes.
- Disable the issue submit button while the request is in flight and restore it in `finally`.
- No purchase-order status rules, amount calculations, authorization, database schema, inventory logic or audit behavior are changed.

## Tests added

- Node helper behavior: key format, stable reuse, company/order isolation, reload persistence and scoped clearing.
- Dashboard static regression: issue form uses the helper and header, blocks concurrent submits, clears only on success/409, and releases the button after completion.
- Existing API regression in `tests/test_commercial.py` continues to verify server-side issue replay and response equality.

## Validation status

- Local validation before remote commit: `tests/test_dashboard.py` and `tests/test_commercial.py` passed; `compileall` and `node --check app/static/app.js` passed.
- GitHub Actions: pending on the exact candidate head; Linux, PostgreSQL 16 and Windows jobs are required.

## Release boundary

This candidate is stacked on Candidate 087 / PR #100. It must not be merged to `main` until its parent PR chain is reviewed and all required checks pass. Organizational GO-LIVE remains NO-GO pending security, identity, backup/DR, 500+ user load/soak, UAT and operational gates.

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

## Validation results — GitHub Actions run 49252596960

Validated exact candidate head: `78b2b458794b7a5ea2319ab5895c33486ed066c8`.

- Overall GitHub Actions result: **SUCCESS** in all three jobs.
- Linux suite: **223 passed, 37 skipped, 1 warning**.
- Windows SQLite suite: **223 passed, 37 skipped, 1 warning**.
- PostgreSQL 16 integration: **SUCCESS**.
- Docker application and PostgreSQL maintenance image builds: **SUCCESS**.
- Docker Compose PostgreSQL runtime smoke: **SUCCESS**; application runtime database role verified as `holding_app`.
- Windows launcher smoke: **SUCCESS**; local SQLite initialization, authenticated health, dashboard HTML and required API routes verified.
- Standalone Windows Portable EXE smoke outside the source checkout: **SUCCESS**.
- Source SHA-256 manifest: **159/159 files verified**; extracted source archive manifest also verified 159 files.
- Windows Portable package ZIP SHA-256 calculated by the Windows CI job: `248e1219a8a7993c5ad4ff13e826348fabfc76338c1b3d20bf41caa567a51cb3`.
- GitHub Actions artifacts: source bundle ID `16734717298`, source manifest ID `16733354544`, Windows Portable ID `16735185759`; all were unexpired at handover and expire on 2027-01-13.
- One Starlette/httpx deprecation warning appears in each Python test suite. PyInstaller also reports an optional missing `psycopg_binary._uuid` hidden import; the standalone EXE smoke still passed.

## Release boundary

This is a dashboard reliability fix only. The server-side purchase-order issue transaction, role checks, item-total validation, order lifecycle and audit event remain unchanged. Candidate 088 is stacked on Candidate 087 / PR #100 and must not merge before its parent PR chain is reviewed. Organizational GO-LIVE remains NO-GO pending security, identity, backup/DR, 500+ user load/soak, browser E2E, UAT and operational gates.

## Release boundary

This candidate is stacked on Candidate 087 / PR #100. It must not be merged to `main` until its parent PR chain is reviewed and all required checks pass. Organizational GO-LIVE remains NO-GO pending security, identity, backup/DR, 500+ user load/soak, UAT and operational gates.

# Candidate143 — Signed ZIP document preflight authorization — 2026-12-24

## Objective

Close the gap between the contract-document ZIP preview and the explicit confirmation step. A ZIP must not be persisted merely because a caller sends `confirm=true`; confirmation must prove that the exact archive was previewed recently for the same company, contract version and idempotency request.

## Implementation

- The preview endpoint remains read-only and returns a short-lived signed `preview_token`.
- The token is HMAC-SHA-256 authenticated with a purpose-specific signing key derived from the configured 32-byte document key.
- The signed payload is bound to the authenticated user ID when authentication is enabled, company ID, contract ID, current contract version, sanitized archive filename, archive byte length, SHA-256 of the exact ZIP bytes and SHA-256 of the Idempotency-Key.
- Token lifetime is 15 minutes. The token contains no document contents and no extracted file payloads.
- The confirmation request must send the token in `X-Document-Archive-Preview`.
- Missing token returns HTTP 428. Tampered, expired, stale, cross-user, cross-company, cross-contract, changed-file or different-idempotency-key tokens return HTTP 409. Non-canonical base64url encodings and tokens larger than 4 KiB are rejected.
- Confirmation still re-inspects the ZIP and persists each file only through the existing encrypted document/write-intent path. Existing per-file idempotency preserves safe retries after partial outcomes.
- The Persian browser UI obtains the token from preview and sends it only after explicit user confirmation.

## Files changed

- `app/documents.py`
- `app/static/app.js`
- `tests/test_documents.py`
- `tests/test_postgres_integration.py`

## Acceptance tests added or updated

- Confirmation without a signed preview token is rejected before any document is stored.
- A token cannot authorize changed ZIP bytes.
- A token cannot be reused with a different Idempotency-Key or authenticated user.
- Tampered and expired tokens are rejected.
- ZIP preview path output strips Unicode format controls, including bidirectional override marks.
- Normal confirmation, replay and partial-retry tests pass the token from the corresponding preview.
- PostgreSQL integration follows the same preview/confirmation contract.

## Security boundaries and remaining work

This closes the preview-to-confirmation substitution gap; it is not a malware-scanning control, an OCR implementation, or a general-purpose archive-ingestion platform. Antivirus scanning, OCR Persian/English, content indexing and broader migration formats remain separate requirements. Tokens are bearer values, so they must be kept in the authenticated client flow and not logged or exposed to third parties.

The implementation is not accepted until all CI jobs pass on the exact final commit, and manual UAT verifies preview cancellation, changed-file rejection, replay, partial retry and tenant isolation. No production readiness or formal ISO certification is claimed.

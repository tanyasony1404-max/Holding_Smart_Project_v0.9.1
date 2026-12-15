# Candidate 100 — Idempotent Contract Signature Evidence Registration

**Date:** 2026-12-15  
**Base:** Candidate 099 / CI 1114 source head `1964354b0cfbc00c7713db53108f9cef318ed4af`  
**Status:** Local implementation candidate; CI and independent review pending. Not pushed, merged, or production-certified.

## Business issue

A signed-copy evidence record could be committed while the HTTP response was lost. Retrying the same `POST /api/contracts/{contract_id}/signatures` request then produced a duplicate-record conflict instead of returning the original successful response. This left the caller unable to distinguish a committed registration from an uncommitted request without separate reconciliation.

## Implemented behavior

- Added optional `Idempotency-Key` support to signature evidence registration.
- A keyed request must also provide `expected_current_version`; otherwise the API returns HTTP 422 before reserving the key.
- The operation locks the contract, binds the request fingerprint to the explicit version and signer/evidence attributes, and uses the existing transactional `api_idempotency_records` facility.
- A stale expected version returns HTTP 409. Its provisional key reservation is rolled back, so a corrected request may safely reuse the key.
- A successful evidence insert, audit event and serialized HTTP 201 response complete in one database transaction.
- An exact retry returns the original body and HTTP 201 with `Idempotency-Replayed: true`, even if the contract has since been archived. Reusing the same key for a changed fingerprint returns HTTP 409.
- Legacy requests that omit both the key and the expected version preserve their prior behavior. Supplying a version without a key adds a version precondition.
- Existing encrypted object readback, content SHA-256 verification, media-type rules, tenant ownership, immutable evidence/review records, review independence and archive readiness rules are unchanged.

## Files changed

- `app/contract_signatures.py`
- `tests/test_contract_signatures.py`
- `tests/test_postgres_signature_review_idempotency.py`
- `docs/SIGNATURE_EVIDENCE_REGISTRATION_IDEMPOTENCY.md`
- `docs/PROJECT_CHECKPOINT.md`
- `docs/CANDIDATE_100_DELIVERY_REPORT_2026-12-15.md`

No database migration was added; migration 033's existing idempotency table is reused.

## Verification actually performed

- `python -m pytest -q tests/test_contract_signatures.py` — **7 passed** after the final test changes.
- `python -m compileall -q app tests` — passed.
- Related SQLite contract/workflow, commercial, audit/auth, document and reporting test groups were run separately; successful groups are recorded in the execution notes. `tests/test_document_process_restart.py` — **2 passed**.
- The candidate-specific tests cover missing expected version (422), stale version (409 with rollback), first create (201), exact replay, changed payload (409), and one evidence row / one idempotency row / one audit event. The archive/review regression also verifies that registration replay remains available after archive.
- PostgreSQL concurrent-create coverage has been added, but was **not run locally**: `psycopg` is missing from this execution environment and no PostgreSQL service is attached. A module-level import error prevented collecting the full suite's PostgreSQL-dependent test modules. The new PostgreSQL test must be run in CI before the candidate is treated as verified.
- A single combined local suite attempt timed out; that attempt is not counted as a passing full-suite result.

## Delivery and release boundary

This candidate is based on the verified Candidate 099 source archive and is not yet represented by a new Git commit or PR because GitHub write access was unavailable in this execution. The previous Candidate 099 Windows Portable package is unchanged and does not contain this Candidate 100 code. No new Windows Portable or release installer is claimed.

GO-LIVE remains **NO-GO**. Required next steps: apply the patch on a GitHub branch, run the full Linux/Windows/PostgreSQL CI matrix on the exact resulting head, review any failures, and obtain independent code/security review. Production release gates remain unchanged, including SSO/MFA, TLS/secrets, production PostgreSQL, backup/restore/DR, monitoring, UAT, browser E2E, security assessment and a 500+ user load/soak test.

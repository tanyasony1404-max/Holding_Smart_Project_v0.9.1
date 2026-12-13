# Candidate 080 — Retention policy and human-controlled document review

Date: 2026-12-13  
Branch: integration/holding-smart-c080-retention-review-2026-12-13  
Base: 23c76c323b1d4f1f7beb18472c9527e36d55b890

## Purpose

Add a tenant-scoped and auditable control surface for CLEANUP_PENDING encrypted document objects. The implementation is intentionally a review workflow, not a deletion feature.

## Delivered

- Company retention policy versions are append-only. A company has no implied default; a senior manager must explicitly set the grace period (1–36,500 days) with a reason before a cleanup review can be opened.
- Candidate assessment is read-only and bounded. It checks the policy and grace period, CLEANUP_PENDING state, contract-document metadata references, presence of the encrypted object, decryption, plaintext SHA-256, and any recorded ciphertext SHA-256.
- Only a senior manager for the same company can read policy/candidates/reviews or change a policy/open/decide a review.
- Review events are append-only and database-guarded: OPENED, HOLD_PLACED, HOLD_RELEASED, RETAINED. Invalid state transitions are rejected.
- Opening a review is rejected when there is no policy, the grace period has not elapsed, a metadata reference exists, or the encrypted object cannot be verified.
- Database RLS policies enforce company isolation in PostgreSQL. SQLite has equivalent immutable-history and state-transition triggers.
- All policy and decision mutations append to the existing hash-chained audit trail.

## Explicit non-capabilities / safety boundary

- No API, worker, trigger, or application route deletes encrypted objects or contract metadata.
- RETAINED means keep the object; it is terminal in this review state machine and does not delete it.
- A held review is blocked until a senior manager records HOLD_RELEASED.
- QUARANTINED objects are not included as cleanup candidates.
- The retention period is an organizational setting; the software does not invent a default or claim a legal retention standard.
- This candidate does not approve any out-of-band manual deletion. A separately specified and independently reviewed disposition process would be required before any deletion capability is considered.

## API

- GET /api/companies/{company_id}/document-retention-policy
- POST /api/companies/{company_id}/document-retention-policy
- GET /api/companies/{company_id}/document-cleanup/candidates?limit=50
- POST /api/companies/{company_id}/document-cleanup/intents/{intent_id}/open-review
- GET /api/companies/{company_id}/document-cleanup/reviews?limit=50
- POST /api/companies/{company_id}/document-cleanup/intents/{intent_id}/decisions

## Validation

- Local SQLite targeted tests: tests/test_document_retention.py, tests/test_document_write_intents.py, tests/test_documents.py, and tests/test_document_process_restart.py.
- PostgreSQL 16 end-to-end coverage added to tests/test_postgres_integration.py, including tenant scope, migration checks, review event transitions, and confirmation that the encrypted object remains.
- CI is required to validate the exact commit across Linux, PostgreSQL 16, and Windows before this candidate is considered verified.

## Deployment and release

- Migration: 038_document_retention_review_controls.sql.
- SQLite initialization runs through initialize_document_retention().
- GO-LIVE remains NO-GO pending independent security review, penetration tests, production secret management, PostgreSQL backup/restore and failover rehearsal, 500+ user soak test, UAT, monitoring, and operational ownership.

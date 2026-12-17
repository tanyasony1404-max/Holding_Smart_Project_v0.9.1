# Candidate 112 — Idempotent document-retention policy and review mutations

## Scope
Candidate 112 extends the shared transaction-scoped `Idempotency-Key` protocol to the three append-only mutations in the company-scoped document-retention workflow:

- `POST /api/companies/{company_id}/document-retention-policy` (`documents.retention_policy.create`)
- `POST /api/companies/{company_id}/document-cleanup/intents/{intent_id}/open-review` (`documents.cleanup_review.open`)
- `POST /api/companies/{company_id}/document-cleanup/intents/{intent_id}/decisions` (`documents.cleanup_review.decision`)

The workflow continues to require `senior_manager` authorization for the selected company. It does not add a deletion capability or change retention policy semantics, grace-period calculation, metadata-reference checks, encrypted-object verification, append-only guards, or review-state transitions.

## Replay contract

- The optional `Idempotency-Key` header inherits the shared 16–128 character ASCII key validation and seven-day retention window.
- Fingerprints include company and complete logical inputs; cleanup review fingerprints also include the target write-intent ID.
- Resource existence and company authorization are validated before replay. The replay lookup occurs before mutable-state validation, so delayed retries return their original response after a later policy or review-state change.
- Same key plus same logical request replays the original HTTP 201 body and sets `Idempotency-Replayed: true`.
- Reuse of the same key with a changed fingerprint returns HTTP 409.
- The idempotency response, append-only policy/review row, and audit event are committed in one transaction. A replay does not add a second policy, review event, or audit event.
- PostgreSQL paths lock the cleanup intent row before key claim and state checks. SQLite retains `BEGIN IMMEDIATE` serialization.

## Changed files

- `app/document_retention.py`
- `tests/test_document_retention.py`
- `tests/test_postgres_document_retention_idempotency.py` (new)
- `.github/workflows/ci.yml`
- `README.md`
- `docs/DOCUMENT_RETENTION_IDEMPOTENCY_CANDIDATE_112.md` (new)
- `MANIFEST.sha256` (regenerated)

## Validation

Local SQLite coverage verifies policy create replay and payload mismatch, cleanup review open replay and mismatch, decision replay after a later HOLD_RELEASED transition, and exactly-once policy/review/audit row counts. A PostgreSQL 16 integration test covers concurrent same-key requests for policy creation, opening a cleanup review, and placing a hold, plus late replay and conflict behavior. The PostgreSQL test is included in the CI integration command; it must run in GitHub Actions before this candidate can be called PostgreSQL-verified.

The document-retention flow never deletes stored objects. Candidate 112 does not add an automatic deletion path.

## Release boundary

This is a source candidate pending complete CI, PostgreSQL concurrency run, independent security review, UAT, backup/restore verification, and operational acceptance. It is not a production release and does not change the project Go-Live status.

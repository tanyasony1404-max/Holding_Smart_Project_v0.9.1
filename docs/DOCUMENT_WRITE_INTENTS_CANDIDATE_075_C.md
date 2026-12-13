# Candidate 075-C — Supervisor-triggered document intent reconciliation

- Baseline: Candidate 075-B / R9 integration branch.
- Endpoint: `/api/companies/{company_id}/document-write-intents/reconcile`
- Authorization: company `senior_manager` membership.
- Status: implementation and test candidate; CI and independent review required; no production promotion.

## Recovery behavior

The endpoint scans a bounded batch of PREPARED and OBJECT_WRITTEN intents in the selected company.

- PREPARED + no final encrypted object: release the current worker lease and leave PREPARED for the client to retry. No file is deleted.
- PREPARED + valid encrypted object: verify AES-GCM/AAD and plaintext SHA-256, record ciphertext SHA-256, move to OBJECT_WRITTEN, then finalize.
- OBJECT_WRITTEN + valid encrypted object: verify plaintext and ciphertext hashes, then finalize.
- OBJECT_WRITTEN + missing object: mark QUARANTINED; do not fabricate metadata.
- Any invalid object, hash mismatch or metadata identity mismatch: mark QUARANTINED; retain available object bytes.
- Contract archived, missing or no longer on the intent's version: mark CLEANUP_PENDING; retain the encrypted object.
- Valid current-version object: insert immutable metadata linked to intent, append a `contract.document_reconciled` audit event, and transition COMMITTED in one DB transaction.
- If the final commit acknowledgement is ambiguous, read the intent on a fresh connection. A committed result is reported as committed; otherwise keep the object and release only the current worker's lease.

## Safety boundary

- No automatic object deletion is performed.
- CLEANUP_PENDING and QUARANTINED require a separately approved retention/cleanup process.
- Batch size is bounded (1–100).
- The operation is tenant-scoped and requires senior-manager company membership.
- This is a manually triggered API operation. A scheduled worker/service identity, monitoring and retry policy are not yet deployed.
- SQLite development mode preserves its existing auth-disabled behavior; production deployment must run with `HOLDING_SMART_AUTH_REQUIRED=true` and PostgreSQL tenant RLS.

## Validation required

- SQLite tests: PREPARED object recovery, PREPARED missing-object retry preservation, OBJECT_WRITTEN missing-object quarantine, mismatch quarantine, lease races.
- PostgreSQL 16: RLS tenant boundary, senior-manager authorization, concurrent reconciler claims, migration 036 and transaction/audit atomicity.
- Windows Portable: file handling, no-clobber semantics, process restart, and manual reconciliation smoke.
- Independent review before merge.

GO-LIVE remains NO-GO. This feature does not yet provide automatic background reconciliation or an approved deletion/retention policy.
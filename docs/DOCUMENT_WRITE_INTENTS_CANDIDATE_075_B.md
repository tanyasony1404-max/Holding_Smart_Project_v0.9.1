# Candidate 075-B — Durable document persistence in API routes

- Baseline: Candidate 075-A intent ledger on R9 / Candidate 076.
- Scope: upload, generated DOCX, and generated PDF routes use the common durable write-intent protocol.
- Status: implementation in the integration candidate; whole-tree CI and independent review required; not merged/released.

## Implemented route protocol

1. Validate membership, tenant, current contract version, file content, and generated document structure.
2. Persist or recover a stable \`document_write_intents\` row before creating the final object.
3. Reserve a short worker lease. A live lease owned by another request prevents parallel writes.
4. Verify an existing encrypted object before reuse, or encrypt to a temporary file and promote with no-clobber semantics. The stored ciphertext SHA-256 is recorded.
5. Advance PREPARED to OBJECT_WRITTEN with lease-owner fencing.
6. In one final database transaction: lock/revalidate contract and intent, insert immutable \`contract_documents\` metadata linked to \`intent_id\`, append audit event, and transition the intent to COMMITTED.
7. If final COMMIT acknowledgement is ambiguous, open a fresh connection and read the intent. If COMMITTED, return the original metadata; otherwise keep the encrypted object and return HTTP 503 with retry guidance. Never delete on an ambiguous outcome.
8. Client retries with the same \`Idempotency-Key\` converge on the same intent/document ID. A changed fingerprint is rejected.

## Storage safeguards

- Encrypted object promotion is no-clobber; a retry cannot overwrite a previously promoted object with a different nonce/ciphertext.
- Existing objects are decrypted with the existing AES-GCM AAD and checked against the plaintext fingerprint; OBJECT_WRITTEN also verifies the recorded ciphertext digest.
- Invalid, missing, or mismatched objects are marked QUARANTINED; cleanup is not performed automatically.
- PREPARED/OBJECT_WRITTEN state transitions and finalization are fenced by the active lease owner.
- PostgreSQL migration 036 enforces tenant RLS, immutable intent identity/history and a trigger requiring a metadata row to reference a matching OBJECT_WRITTEN intent.
- SQLite initialization includes compatible schema upgrades and equivalent state/identity/metadata checks.

## Current limitations — not complete Candidate 075

- No scheduled reconciler/worker is yet implemented. Recovery currently resumes when the client retries with the same Idempotency-Key; stale intents without a client retry need a future worker.
- CLEANUP_PENDING and QUARANTINED objects are not automatically deleted; no retention/grace-period policy has been applied.
- The storage target remains the current encrypted filesystem. No S3-compatible/object-store adapter or versioned conditional-write support is included.
- A client that omits Idempotency-Key retains backwards compatibility but cannot guarantee replay after a lost response; clients should send a stable key for retryable document writes.
- Full PostgreSQL concurrency, ambiguous-commit injection, Windows file-system and process-crash/restart tests must pass before this candidate is eligible for review/merge.

## Required next steps

- Run the full Linux, PostgreSQL 16, Windows and portable CI against the exact resulting commit.
- Add a dedicated PostgreSQL same-key concurrent document route test and stale-lease fencing test.
- Implement a tenant-safe reconciler with grace period, lease fencing, read-after-reconnect, and quarantine/no-delete rules.
- Add backup/restore checks for the new ledger and explicit failure-injection tests at each filesystem/DB boundary.
- Independent security/code review before merging; production GO-LIVE remains NO-GO.

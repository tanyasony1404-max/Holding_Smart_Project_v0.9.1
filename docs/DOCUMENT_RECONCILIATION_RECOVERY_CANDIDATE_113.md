# Candidate 113 — Document Reconciliation Retry and Batch Hardening

## Confirmed gap
The reconciler already used a per-intent lease and fenced the final state transition. However, an unexpected filesystem `OSError` while constructing the document store, checking object metadata, reading ciphertext, or hashing ciphertext could escape before the final database block. That left a valid `PREPARED`/`OBJECT_WRITTEN` intent leased until lease expiry. In addition, the `next_attempt_at` column and its index existed but were not used by the batch selector or transient failure path. Repeated supervisor polls could therefore re-attempt a temporarily unavailable storage volume without backoff.

## Changes
- `EncryptedDocumentStore.exists()` now uses `stat()` and returns `False` only for `FileNotFoundError`; other I/O errors propagate to the reconciler for controlled retry rather than being mistaken for a missing object.
- Reconciliation handles transient filesystem `OSError` and store-configuration HTTP 503 responses by releasing only the current worker's lease, recording a sanitized machine error code, and scheduling exponential backoff from 5 seconds to 5 minutes.
- A `PREPARED` intent that is waiting for its object also releases its own lease and is deferred briefly rather than being selected on every supervisor poll.
- Reconcile batch selection now filters on `next_attempt_at` and prioritizes unleased/expired-lease rows before currently leased rows. SQLite and PostgreSQL use separate portable time predicates.
- Candidate 113 does not add batch-wide idempotency, automatic deletion, a new migration, or a new state transition. Existing row lease, tenant authorization, audit transaction, immutable metadata and forward-only state rules are preserved.

## Tests added
- SQLite: injected transient storage read failure releases lease, sets sanitized retry state, prevents immediate hot-loop, and successfully commits after the retry time becomes due; exactly one metadata row and one audit event remain.
- SQLite: two simultaneous supervisor requests on the same intent produce one active read/commit and a `busy_or_changed` response from the second request; exactly one metadata row and one audit event remain.
- SQLite: an older actively leased intent does not consume a batch of size one ahead of a newer unleased due intent.
- PostgreSQL 16 integration tests cover the two-worker lease scenario and transient storage error/backoff/recovery. The PostgreSQL test file is included in the CI integration command and guarded by a static CI-selection test.

## Local verification
- `python -m compileall -q app tests migrations` — passed.
- `tests/test_document_write_intents.py` — 15 passed.
- Document and worker regression group (`test_document_write_intents`, `test_document_process_restart`, `test_document_reconciler_worker`, `test_document_retention`, `test_documents`, `test_document_generation`) — 45 passed.
- Cross-cutting auth/audit/database/security group (`test_auth`, `test_audit`, `test_database`, `test_security_headers`) — 33 passed.
- Total across the two focused groups — 78 passed. These were run as two separate commands; no full-repository test pass is claimed.

## Verification limitations / gate
- PostgreSQL 16 integration tests were added but not executed locally: the runtime does not have `psycopg`, `DATABASE_URL`, or a PostgreSQL service.
- GitHub Actions could not be inspected or triggered in this session because the GitHub connector is unavailable. The project checkpoint requires Candidate 112's PostgreSQL CI result before Candidate 113 can be promoted; that prerequisite remains open.
- Chromium E2E, full repository tests, Windows Portable packaging, independent security review and UAT are not claimed as passed.

## Release boundary
Candidate 113 is a local, tested-in-part engineering candidate, not an accepted or merged release. No `main` branch modification, remote branch, PR, or remote CI run is claimed. Go-Live remains **NO-GO** pending the project security, UAT, PostgreSQL/browser CI, DR/restore, SSO/MFA, TLS/secrets, audit-retention and enterprise load gates.

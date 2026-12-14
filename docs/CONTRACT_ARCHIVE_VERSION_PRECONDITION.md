# Version-pinned contract archive transition

## Problem

The contract archive readiness panel evaluates a specific current contract version. Before this change, the archive POST used only the contract ID, tenant and target state. The backend correctly rechecked approval and signature evidence, but it could archive a newer version if the current version changed after the UI readiness check and the newer version became eligible before the archive write.

This is a time-of-check/time-of-use gap: the write did not carry the version the user actually confirmed.

## API change

`POST /api/contracts/{contract_id}/transition?target=archived` accepts an optional `expected_current_version` query parameter.

When supplied, the server compares it with the locked contract row after tenant/role authorization and before claiming the idempotency key. A mismatch returns HTTP 409 with a refresh/readiness message; the key is not reserved and no business/audit write occurs.

Legacy clients may omit the parameter and retain their prior behavior. The server-side approval and independent signature-review gates plus the database trigger remain authoritative.

## Browser behavior

The archive action already reloads readiness immediately before the write. It now also transmits that exact `readiness.current_version` as `expected_current_version`, alongside the existing `Idempotency-Key`. The same version remains in the client-side request fingerprint.

If a version changes between readiness and write, the API rejects the stale command. The user must refresh readiness and confirm the current eligible version rather than silently archiving a newer version.

## Idempotency and transaction guarantees

The version precondition is checked before `_claim_idempotency`; a stale request therefore does not reserve a key. A valid request continues using the existing transaction-scoped `contracts.archive` operation, whose fingerprint includes current_version and approved_version. The archive status update, single `contract.archived` audit event and stored response remain atomic. A same-key retry after commit replays the original response even though archive_status has changed.

No database schema or migration change is required.

## Regression coverage

SQLite coverage now verifies stale-version HTTP 409, absence of an idempotency row for that rejected request, successful archive with the same key after correcting the version, exact response replay, one idempotency record, one archive audit event and UI transmission of the readiness version.

PostgreSQL 16 integration coverage verifies the same stale-version precondition and runs two concurrent archive requests using the same key and version. Both callers must receive the same HTTP 200 result, exactly one response must be marked as replayed, and only one idempotency record and one archive audit event may be written.

## Release gate

CI must be green on the exact Candidate 098 head across Linux/SQLite, PostgreSQL 16 and Windows smoke/Portable build. The PR remains stacked on Candidate 097 and must not be merged out of order. Organizational GO-LIVE remains NO-GO pending independent security review, production PostgreSQL deployment, backup/restore and DR, 500+ user load testing, UAT, monitoring and operational readiness.
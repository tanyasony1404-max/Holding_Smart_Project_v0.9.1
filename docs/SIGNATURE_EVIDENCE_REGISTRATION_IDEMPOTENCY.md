# Candidate 100 — Idempotent Contract Signature Evidence Registration

## Scope

Make `POST /api/contracts/{contract_id}/signatures` retry-safe without changing the existing signature evidence, independent review, approval, or archive requirements.

## API contract

- Legacy clients that omit both `Idempotency-Key` and `expected_current_version` retain the existing behavior.
- When `Idempotency-Key` is supplied, `expected_current_version` is mandatory; missing version returns HTTP 422 before reserving a key.
- If a supplied expected version is stale, the operation returns HTTP 409 and the transaction rolls back its provisional idempotency reservation.
- A successful request reserves and completes `contracts.signature_evidence.record` in the same transaction as the evidence row and audit event.
- An exact retry returns the original HTTP 201 body and `Idempotency-Replayed: true`, including after the contract is later archived.
- Reuse of the same key with a different payload/version returns HTTP 409.
- The existing document ownership/version check, encrypted object read, SHA-256 byte verification, allowed media types, uniqueness constraint, and immutable audit trail remain in force.

## Implementation

- Reuse the existing `api_idempotency_records` table and transactional helper; no migration is required.
- Fingerprint the company, contract, explicit version, signer identity/capacity/authority, signing method, UTC-normalized signing time, and evidence document ID.
- Lock the contract row before key reservation (PostgreSQL `FOR UPDATE`; SQLite `BEGIN IMMEDIATE`).
- Replay committed work before checking mutable lifecycle state, then require exact current-version approval for new work.

## Verification

- SQLite tests cover missing version, stale-version rollback, successful create, exact replay, payload mismatch, and exactly one evidence row/idempotency record/audit event.
- PostgreSQL integration test covers concurrent duplicate registration, exactly one replay, payload mismatch, and replay after archive, with one evidence row and one audit event.
- The PostgreSQL test is only considered executed when the PostgreSQL CI environment runs it; a local skip is not a pass.

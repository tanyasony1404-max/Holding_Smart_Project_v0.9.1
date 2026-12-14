# Version-pinned idempotency for contract submission and approval

## Problem

The contract submit and approval endpoints already used the shared idempotency store, but the server derived the fingerprint version from the mutable `contracts.current_version` field. The dashboard key scope also omitted the version. If version 1 was rejected, a corrected version 2 was created, and the version-1 response had been lost, retrying the original command could be evaluated against version 2 and return a conflict rather than the stored version-1 response.

## API behavior

The following endpoints now accept an optional explicit `version_number` query parameter:

- `POST /api/contracts/{contract_id}/submit`
- `POST /api/contracts/{contract_id}/approvals`

When omitted, the current contract version is used, preserving the legacy API contract. When supplied, the version row must exist and the request fingerprint is built against that exact version.

The server retrieves the scoped contract and target immutable version, then claims/checks the actor-scoped idempotency key. A matching committed request replays its original HTTP response before current-version/status guards are evaluated. Thus a previously successful or rejected command on version 1 can be recovered after version 2 becomes current.

For a new command, the target version must still be the current version. A fresh key targeting an old version is rejected with HTTP 409. Reusing an old key for a different version changes the canonical fingerprint and also returns HTTP 409. The approval history, maker-checker controls, role checks and sequential stage rules remain intact.

No schema migration or new idempotency table was added. Existing migration 033 and the shared helpers are reused. The contract row is locked/serialized, and the version-scoped key claim, decision/submission write, audit event and stored response remain in the same transaction.

## Browser behavior

The contract workflow form now resolves the selected contract's current version and sends it explicitly for submission and approval. The pending key scope includes company, contract, version and stage where applicable. The key survives uncertain network failures and is cleared only after a successful response. The form disables concurrent submit while the request is in flight.

Archival behavior is intentionally unchanged in this candidate: the existing readiness and approved-version gate remains the sole gate and archival continues to use its existing endpoint and fingerprint.

## Regression coverage

SQLite tests cover:
- Submit version 1 and reject version 1 with independent command keys.
- Create corrected immutable version 2.
- Replay the exact version-1 submit and rejection responses after version 2 is current.
- Reject reuse of either key when explicitly targeting version 2.
- Submit version 2 with a fresh key.
- Verify exactly one approval record/audit event for version 1 and separate submit events for versions 1 and 2.
- Confirm dashboard keys and requests include the explicit version.
- Confirm legacy clients without a version parameter still target current_version.

PostgreSQL 16 tests create separate authenticated author and reviewer identities, run the same rejection/version-2/replay scenario, verify version-scoped conflicts and check the audit trail.

## Release gate

CI is the execution evidence. Do not merge this stacked PR until Linux, Windows and PostgreSQL 16 jobs are green on its exact head and the parent PR chain is independently reviewed. Organizational GO-LIVE remains blocked on production PostgreSQL deployment, security review, backup/restore and DR evidence, 500+ user load testing, UAT, monitoring and operational readiness.

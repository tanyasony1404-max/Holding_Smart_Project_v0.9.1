# Require an explicit version for idempotent contract archival

## Problem

Candidate 098 introduced `expected_current_version` on archive writes and the readiness UI already sends it. However, the parameter remained optional even when the caller supplied `Idempotency-Key`. That allowed a retry-safe archive request to be recorded without explicitly identifying the exact version the caller had checked.

## API contract

For `POST /api/contracts/{contract_id}/transition?target=archived`:
- If `Idempotency-Key` is present, `expected_current_version` is now mandatory. If omitted, the request returns HTTP 422 before reserving the key.
- If the supplied version differs from the locked contract row, the request returns HTTP 409 before reserving the key or writing audit/state.
- If the supplied version matches, existing `contracts.archive` idempotency behavior is unchanged: same actor/company/operation/key/payload replays the original response; changed payload conflicts.
- Legacy callers that omit both `Idempotency-Key` and `expected_current_version` retain the previous transition contract. Callers that provide only the version still receive stale-version protection.

This is intentionally scoped to archive transitions; no global idempotency helper change or schema migration is introduced.

## Regression coverage

SQLite tests verify that a key without a version gets HTTP 422 and creates no idempotency row, the same key can then be used with an explicit stale version and gets 409 with no reservation, and the same key can finally be used with the correct version to archive and replay the exact response. Audit and idempotency cardinality remain exactly one.

PostgreSQL 16 integration tests run the equivalent missing-version 422 and stale-version 409 checks against the admin view of the idempotency table, then verify two concurrent same-key/same-version archive requests produce identical HTTP 200 responses, one replay marker, one idempotency record and one archive audit event.

## Compatibility and release gate

The current dashboard already sends `expected_current_version` alongside its idempotency key, so the intended UI contract remains compatible. Older integrations that send only an Idempotency-Key must add the expected version; integrations omitting both fields continue to work as before.

CI must pass Linux/SQLite, PostgreSQL 16 and Windows on the exact PR head. The PR is stacked on Candidate 098 and must be merged only after its parent chain and independent code/security review. Organizational GO-LIVE remains NO-GO pending production PostgreSQL, security review, backup/DR, 500+ user load testing, UAT, monitoring and operational readiness.
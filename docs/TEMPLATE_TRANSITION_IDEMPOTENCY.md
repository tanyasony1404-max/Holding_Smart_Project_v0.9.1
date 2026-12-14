# Idempotent contract-template lifecycle transitions

## Problem

The template lifecycle endpoints for submit, approve, publish and retire previously changed state and emitted an audit event, but did not accept an Idempotency-Key. If the operation committed and the browser lost the response, the user retried against the new state and received a state conflict rather than the original success result.

## API contract

The following endpoints now accept an optional `Idempotency-Key` and an optional `version_number` query parameter:

- `POST /api/templates/{id}/submit`
- `POST /api/templates/{id}/approve`
- `POST /api/templates/{id}/publish`
- `POST /api/templates/{id}/retire`

When an Idempotency-Key is supplied, version_number is required. The request fingerprint contains company, template ID, action and expected version. The operation key is also action- and template-scoped and the shared idempotency store additionally scopes by authenticated actor.

A retry with the same actor, company, action, version and key replays the original HTTP 200 response with `Idempotency-Replayed: true`, even when a later lifecycle action has changed the version state or the template has been retired. Reusing the same key for a different version or action returns HTTP 409. A new key for a stale/non-current version retains the existing HTTP 409 state guard.

Legacy clients that omit Idempotency-Key and version_number retain the previous route contract: the current version is targeted and normal state guards apply. New callers that send an Idempotency-Key without version_number receive HTTP 422 rather than an ambiguous replay scope.

## Authorization and lifecycle invariants

Authorization remains ahead of idempotency replay:
- Submit requires specialist permission and company-scope template.
- Approve requires manager permission and the existing creator/approver separation rule.
- Publish preserves the personal-owner path and the independent senior-manager publishing rule for company templates.
- Retire requires senior-manager permission.

Replay lookup can read an inactive template row solely to recover a committed result. New operations against an inactive template remain rejected. Version rows are fetched by company, template and explicit version; the replay check happens before the new-command state preconditions. The active-only lookup behavior remains the default for all other workflow queries.

No schema migration or new idempotency table is introduced. Existing migration 033 and the shared transaction helpers are reused. Key reservation, state mutation, audit event and stored response are committed in the same transaction. SQLite uses `BEGIN IMMEDIATE`; PostgreSQL uses the existing transaction adapter and row lock.

## Browser behavior

The governance action handler now:
- creates a cryptographically random key scoped by company/template/action/version;
- sends the expected version and Idempotency-Key together;
- persists pending keys in sessionStorage with an in-memory fallback;
- retains the key after uncertain network errors and clears it only after a successful HTTP response;
- disables the clicked action while the request is in flight.

## Regression coverage

SQLite tests cover exact response replay after subsequent approve/publish/retire actions, replay after retirement, changed-version conflict, one audit event and one idempotency record per action, plus concurrent same-key submit requests. Dashboard tests verify the expected version, stored key, retry retention and in-flight button guard.

PostgreSQL 16 tests cover authenticated author/reviewer/publisher role boundaries, replay after lifecycle changes and retirement, version mismatch conflict, exactly one audit event per transition and concurrent same-key submit requests. These tests are added to the existing PostgreSQL workflow-test module already selected by CI.

## Release gate

CI is the execution evidence. Code inspection and tests in source are not a substitute for green Linux, PostgreSQL 16 and Windows CI. The PR is stacked on Candidate 095 and must not be merged before the parent chain is reviewed. Production GO-LIVE remains blocked on independent security review, production PostgreSQL deployment, backup/restore and DR evidence, 500+ user load testing, UAT, monitoring and operational readiness.

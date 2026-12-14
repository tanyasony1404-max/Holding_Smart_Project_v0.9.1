# Idempotent creation of contract-template revisions

## Problem
Creating a new template revision moves the template's current version from a published snapshot to a new draft. If the server commits that write but the browser loses the HTTP response, resending the same request previously returned a state conflict. The revision was not duplicated, but the client could not recover the original success response.

## API behavior
POST /api/templates/{template_id}/revisions accepts an optional Idempotency-Key. The operation is scoped by company, authenticated actor, operation and template ID using the shared idempotency store (migration 033). A retry with the same key and normalized payload replays the original HTTP 201 response. The same key with a changed payload returns HTTP 409. A new key while the current version is already a draft retains the existing HTTP 409 precondition.

## Transaction and access boundary
The request starts one database transaction, establishes tenant authorization, locks the template row and checks personal-template ownership before claiming the idempotency key. The key reservation, new immutable draft version, template current-version update, audit event and completed response are committed atomically. PostgreSQL uses SELECT FOR UPDATE; SQLite uses BEGIN IMMEDIATE.

The lookup used for replay includes retired template rows. Therefore a committed retry can recover the original response after the template's lifecycle changes, while a new operation is rejected when the template is inactive. Company authorization and personal-template owner checks still apply before replay.

## Browser behavior
The revision form canonicalizes name, body and category by trimming whitespace, calculates a SHA-256 payload fingerprint and stores a pending key per company/template scope in sessionStorage. The in-memory fallback preserves the same command when browser storage is unavailable. A changed payload rotates the key. The submit button prevents overlapping requests; a successful response clears only the matching scope. An uncertain network failure keeps the key for retry.

## Regression coverage
- SQLite: exact response replay after the current version becomes DRAFT, changed-payload conflict, new-key state conflict, exactly one draft version and audit event, and dashboard key wiring.
- PostgreSQL 16: authenticated template author/reviewer/publisher flow, concurrent same-key revision requests, exact replay, mismatch conflict, and preservation of the previously published snapshot.
- CI is the authoritative execution evidence; source inspection alone is not test evidence.

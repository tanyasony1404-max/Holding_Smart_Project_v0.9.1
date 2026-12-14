# Idempotency for contract creation from a published template

## Behavior
The template-to-contract endpoint accepts an optional Idempotency-Key. The key is scoped by tenant, authenticated actor, operation, and template ID through the shared idempotency store (migration 033). A retry with the same key and payload returns the original HTTP 201 response. Reusing the key with a different payload returns HTTP 409. A new key with a duplicate company contract number retains the existing HTTP 409 behavior.

## Transaction and concurrency boundary
The request starts one database transaction. Company authorization is established before accessing the shared idempotency table. The key reservation, published-template row lock, contract insert, immutable version-1 body snapshot, audit event, and completed response are committed together. PostgreSQL uses SELECT FOR UPDATE on the template row; SQLite uses its BEGIN IMMEDIATE transaction. A concurrent duplicate request waits on the unique idempotency key and then replays the committed response.

The idempotency claim is checked before current template state. This is intentional: a retry after the first request committed must still retrieve the created contract even if the source template was subsequently retired or republished. Tenant authorization and actor scoping still apply.

## Browser behavior
The contract-from-template form stores a pending key per company/template scope in sessionStorage and keeps an in-memory fallback when storage is unavailable. The same payload reuses its key after an uncertain network failure or reload. A changed payload rotates the key. Concurrent submissions from the same form are blocked while a request is in flight. A successful response clears only that form scope.

## Validation
- SQLite: identical retry/replay, same-key payload mismatch, duplicate contract-number conflict, concurrent same-key submission, and dashboard header/storage wiring.
- PostgreSQL 16: authenticated template governance workflow, two concurrent same-key submissions, exactly one contract/version/audit event, and mismatch conflict.
- CI remains the authoritative evidence for the integrated branch. A local helper-only test is not a substitute for API or PostgreSQL integration.

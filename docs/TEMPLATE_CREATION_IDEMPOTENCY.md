# Idempotent creation of contract templates

## Problem
Creating a template creates both the template row and its initial immutable DRAFT version and audit event. If the transaction committed but the browser lost the HTTP response, resending the same form previously hit the unique company/template-code constraint and returned HTTP 409 instead of the original success result.

## API behavior
POST /api/templates accepts an optional Idempotency-Key. The operation uses the shared idempotency store (migration 033) and is scoped by company, authenticated actor, operation and key. A retry with the same key and payload replays the original HTTP 201 response. A changed payload with the same key returns HTTP 409. A new key for an already-used company template code retains HTTP 409.

The company/actor scope prevents one manager from receiving another manager's stored creation response. Personal template creation still requires authentication and remains owner-scoped.

## Transaction boundary
The request starts one database transaction. Company authorization is established before claiming the key. The key reservation, template row, initial version-1 DRAFT snapshot, audit event and completed HTTP response are committed atomically. SQLite uses BEGIN IMMEDIATE; PostgreSQL uses the existing transaction adapter. A competing same-key request waits for the unique key reservation and then replays the committed result.

## Browser behavior
The template creation form normalizes required text, computes a SHA-256 payload fingerprint and persists a pending key per company/scope/template-code. It keeps an in-memory fallback when sessionStorage is unavailable, rotates the key when payload changes, preserves it after network/timeout/5xx uncertainty, and disables parallel form submission. A successful response clears only the matching scope.

## Regression coverage
- SQLite: exact replay, mismatch conflict, duplicate template-code conflict with a new key, one template/initial version/audit/idempotency record, same-key concurrency and dashboard wiring.
- PostgreSQL 16: authenticated same-key concurrency, payload mismatch, actor isolation within a tenant, immutable initial version and one creation audit.
- Personal template creation without login remains HTTP 401.

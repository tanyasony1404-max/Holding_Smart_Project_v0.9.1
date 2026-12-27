# Candidate 075 — Durable Document Write Intent Ledger

- Project: `Holding_Smart_Project_v0.9.1`
- Baseline: R9 / Candidate 076 branch head `4d862ccc9ef08ffadd4298f3019198a8f1d57c40`
- Implementation slice: **075-A — durable intent schema and state primitives**
- Status: implementation in candidate branch; not merged; not a production feature yet.

## What this slice implements

1. PostgreSQL migration `036_durable_document_write_intents.sql`.
2. SQLite initialization for the same intent ledger, including a compatibility path for older local databases that adds a nullable `contract_documents.intent_id` column without rewriting existing records.
3. Tenant-scoped intent metadata, immutable identity fields, append-only intent history, and a forward-only state-transition guard.
4. Database state helpers in `app/document_write_intents.py`:
   - canonical request fingerprinting;
   - create-or-get by company / creator / operation / idempotency key;
   - tenant-scoped read;
   - compare-and-set state transitions;
   - idempotent replay of the same state transition and rejection of changed ciphertext hashes.
5. SQLite tests for lifecycle, idempotency mismatch, company scoping, immutable identity, and deletion prevention.
6. PostgreSQL migration checks for RLS, trigger installation, metadata linkage, and runtime privileges.

## State model

```text
PREPARED -> OBJECT_WRITTEN -> COMMITTED
    |             |
    v             v
CLEANUP_PENDING   CLEANUP_PENDING
    |             |
    v             v
FAILED          FAILED

PREPARED / OBJECT_WRITTEN / CLEANUP_PENDING -> QUARANTINED
```

`COMMITTED`, `FAILED`, and `QUARANTINED` are terminal. An idempotency key with the same canonical request fingerprint returns the existing intent. Reusing the same key with a different fingerprint is rejected.

## Important implementation boundary

This is **not yet the complete Candidate 075 protocol**. The three document routes (upload, DOCX generation, PDF generation) still use the existing Candidate 074 persistence sequence and do not yet create or advance intents. The new `intent_id` field is nullable to preserve historical document rows. No reconciler worker, lease claimant, crash-recovery command, quarantine interface, or retry-after-ambiguous-COMMIT API is included in this slice.

Do not deploy or merge this foundation as a claim that orphan recovery is solved. It establishes database primitives first. The next slice must route all three write paths through PREPARED → OBJECT_WRITTEN → (metadata + audit + COMMITTED in one transaction), preserve objects on ambiguous commit, and add read-after-reconnect/reconciliation behavior.

## Validation required before merge

- Linux SQLite full suite including the new intent tests.
- PostgreSQL 16 migration + RLS/trigger assertions.
- Windows SQLite full suite and portable EXE smoke.
- Independent review of SQL privileges, transition trigger, and legacy SQLite upgrade path.

## Explicit non-goals

- No changes to approval rules, signature review, archive eligibility, commercial decisions, user roles, or product version.
- No deletion of old document files or metadata.
- No merge to `main` or GO-LIVE authorization.

# Candidate 079 — Process-restart document recovery

Date: 2026-12-13  
Scope: durable encrypted contract-document writes and reconciliation.

## Change

Add an operating-system subprocess integration test that closes the parent application's test client, starts a new Python process, imports the application afresh, reconnects to the same SQLite database and encrypted object root, and runs the existing tenant-scoped reconciliation endpoint.

The test covers both durable crash windows:

1. PREPARED: the intent row was committed and the encrypted object was promoted, but the process stopped before persisting OBJECT_WRITTEN.
2. OBJECT_WRITTEN: the object and its ciphertext digest were recorded, but the process stopped before contract-document metadata, audit event, and COMMITTED were committed.

The child process must converge to COMMITTED, create one matching metadata row tied to the original intent and object key, preserve the recorded plaintext SHA-256, and decrypt to byte-identical original content.

## Safety assertions

- The test verifies the response reports automatic_deletion: false.
- The encrypted object remains present after recovery.
- Existing no-delete behavior for CLEANUP_PENDING and QUARANTINED is unchanged.
- The child uses the same tenant, contract, version, document ID, object key, and database as the parent; it invokes the reconciliation API rather than bypassing the recovery service.

## Local validation

- tests/test_document_process_restart.py: 2 passed.
- Existing affected-area suites were also run separately: document write intents (14 passed), document routes (9 passed), contracts (13 passed), contract signatures (6 passed), workflow (15 passed), and contract assignments (4 passed).
- The full local suite is not declared successful. This local container lacks psycopg, required to collect PostgreSQL test modules, and combined local invocations did not finish within the execution window. Hosted CI is required for Linux, PostgreSQL 16, and Windows validation.

## Remaining boundary

This validates process restart and the two selected application crash windows on the local filesystem/SQLite adapter. It does not validate abrupt power loss, disk/controller failure, filesystem corruption, container/host failure, PostgreSQL failover, backup restoration, or disaster recovery. Those remain separate pre-production tests. GO-LIVE remains NO-GO pending independent review, security and operational gates.

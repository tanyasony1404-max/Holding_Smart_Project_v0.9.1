# Candidate 086 — workflow idempotency conflict recovery

Date: 2026-12-13

## Problem

The submit-for-approval, approval-decision and archive controls already send durable Idempotency-Key values. However, the dashboard retained a pending key after an HTTP 409 from the authoritative server. A later retry could remain blocked by a key whose request fingerprint belonged to an older contract version or a now-invalid lifecycle precondition.

The UI must distinguish a definitive server conflict from an uncertain transport failure:
- HTTP 409 means the server rejected the attempted state transition or idempotency fingerprint; release only that operation's pending key.
- Network failures, timeouts and 5xx responses remain uncertain; keep the key so the same committed operation can be safely replayed.

## Implementation

- Track the exact pending workflow scope for submit, approval decision and archive operations.
- On HTTP 409 only, clear the matching operation key; do not clear another company, contract, stage or action.
- Preserve the key for all other errors, including lost responses and server errors.
- Preserve the existing authoritative server checks: approval sequence, current contract version, independent signature review and database archive guards are unchanged.
- Add a Node behavior test for key stability, per-stage isolation, changed fingerprint rotation, reload persistence and scoped clearing.
- Add test assertions that all three workflow actions set their scope and only the active scope is cleared on HTTP 409.

## Validation results

GitHub Actions run `49128091256` completed SUCCESS on code commit `d0f754f468a3fb3c75889fc733bc2affa090ff78`:

- Linux: 218 passed, 37 skipped, 1 warning.
- Windows SQLite: 218 passed, 37 skipped, 1 warning.
- PostgreSQL 16 integration: SUCCESS.
- Docker application and PostgreSQL maintenance image builds: SUCCESS.
- Windows launcher and standalone portable EXE smoke: SUCCESS.
- Local `tests/test_dashboard.py` and `tests/test_workflow.py`: 32 passed; `node --check` and `compileall` passed.
- Source Manifest: 157/157 verified; Windows Portable Manifest: 1,510/1,510 verified, no mismatches or missing entries.
- Source ZIP SHA-256: `3d0d3481603664a3c869cc1d1eadd098171ed7a3c3f176437dd911595a9c43a6`.
- Windows Portable ZIP SHA-256: `02e50fe96732386f8120bd24c644eefcb72503a789f5855f601597a33f3e1be4`.
- Release bundle ZIP SHA-256: `459bc59c1511f16bb431b2e024efe36828a852d921d9e138baea0efae10290ce`.

## Release boundary

This is a user-interface recovery fix only. It does not relax business rules or change database/approval/archive semantics. Candidate 086 is stacked on Candidate 085 and must pass all CI jobs and independent review before merge.

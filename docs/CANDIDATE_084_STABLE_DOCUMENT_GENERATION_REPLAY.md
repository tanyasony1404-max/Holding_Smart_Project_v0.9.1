# Candidate 084 — deterministic idempotent contract document generation

Date: 2026-12-13

## Problem

The DOCX/PDF generation endpoints accepted `Idempotency-Key`, but rendered the document before the write-intent ledger compared its output digest. A template containing `{{generated_at}}` could therefore render a different payload on a retry after a second boundary. DOCX packaging also stamped every ZIP member with the wall-clock time, changing the binary hash even when all rendered XML and visible text were identical.

## Implementation

- Added `document_generation_requests`, a durable reservation keyed by company, actor, operation kind and idempotency key.
- The reservation binds contract ID/current version, the published template identity/version, the immutable contract/template values used for rendering and the body snapshot through a SHA-256 request fingerprint.
- The first request stores one UTC `rendered_at` value before rendering. Retries reuse it; a different logical source payload with the same key returns HTTP 409.
- Added append-only/immutable protections and contract-version/company association checks in SQLite. Added PostgreSQL migration `040_stable_document_generation_request_time.sql` with forced tenant RLS, insert guard, immutability trigger and least-privilege grants.
- Normalized DOCX ZIP member timestamps to the fixed ZIP epoch (1980-01-01) without changing member contents or compression methods. This removes archive metadata as a source of retry hash changes.
- Kept the existing encrypted document write-intent lifecycle, content digest checks, audit event, approval rules, signature review gate and archive gate intact.

## Validation performed locally

- `python -m compileall -q app migrations tests`: passed.
- Targeted suite `tests/test_document_write_intents.py`, `tests/test_documents.py`, `tests/test_document_generation.py`: **33 passed** after fixing a DOCX ZIP-metadata nondeterminism found by the regression test.
- The regression test generates from a published template containing `{{generated_at}}`, retries after a 1.1-second boundary, verifies the same document ID and encrypted download bytes, confirms the timestamp appears in the Word text, and verifies one reservation and one contract-document row.
- The reservation test also runs two SQLite workers against the same key and verifies they converge on one timestamp and one database row.

## Validation not completed locally (CI validation passed)

- PostgreSQL integration execution was not available in this local container because `psycopg` is not installed. Installing project extras could not complete because package-index networking is unavailable in this container.
- The non-PostgreSQL full suite exceeded the local command time limit before completion; no full-suite pass is claimed.
- GitHub Actions run `49124117453` completed SUCCESS on commit `f593c1c023203dbe0b59045b237ceb0cc5515aba`: Linux 215 passed / 37 skipped / 1 warning; Windows SQLite 215 passed / 37 skipped / 1 warning; PostgreSQL 16 integration SUCCESS; Docker builds and Windows launcher/standalone portable EXE smoke SUCCESS.
- Source archive manifest: 155/155 files verified, no mismatches or missing entries. Windows portable package manifest: 1,510/1,510 files verified, no mismatches or missing entries.
- Source ZIP SHA-256: `073fe68a8477441c343fb8c310a567e8a44056a2b9bc449aff7a0bc6d12ece26`. Windows portable ZIP SHA-256: `ee71316170f3c16533e250eece47aa72680cb58b2d25fa1cd169ff9b664c6d2d`.
- The code CI is green; this documentation-only checkpoint update will receive its own branch CI run.

## Release boundaries

This candidate is stacked on Candidate 083 and must not be merged directly to `main` before review. No changes were made to contract approval, signature verification, archive-readiness or archival gates. The Windows SQLite package remains a single-machine development/demo build. Organizational GO-LIVE remains NO-GO pending independent security review/penetration test, production identity and secret management, PostgreSQL backup/restore/failover rehearsal, 500+ user soak, UAT, monitoring, rollout controls and operational ownership.

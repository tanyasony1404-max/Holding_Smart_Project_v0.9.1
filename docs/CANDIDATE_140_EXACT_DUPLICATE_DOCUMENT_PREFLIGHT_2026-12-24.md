# Candidate140 — Exact duplicate document preflight — 2026-12-24

## Purpose

Add a safe, tenant-scoped way to identify byte-identical contract attachments before a user uploads another copy. Existing encrypted objects and immutable document metadata must never be merged, replaced or deleted automatically.

## Implemented

- New read-only API: POST /api/companies/{company_id}/documents/exact-duplicate-check.
- Accepts one file through multipart upload; validates the original filename, supported file signature/media type and the existing 10 MiB size ceiling.
- Computes SHA-256 in memory and looks for exact matches in contract_documents for the authenticated company only.
- Requires the existing specialist company authorization level.
- Uses a company/hash/created-time index on PostgreSQL (migration 043) and the matching SQLite initializer index, so the exact-hash lookup avoids a full document-table scan.
- Returns at most 20 matching document descriptors, a total count, a truncation flag and automatic_merge=false.
- Does not persist the submitted preflight bytes, create a write intent, create an audit mutation, or change existing document records.
- Does not modify the ordinary document upload route, its metadata response, its idempotency fingerprint or its replay behavior.
- Keeps the tenant predicate in every database query; no cross-company matches are returned.

## API response contract

Fields:

- company_id, sha256, size_bytes, media_type
- duplicate_check.status: exact_match_found or no_exact_match_found
- duplicate_check.match_type: sha256
- duplicate_check.match_count: all matching rows in the current company
- duplicate_check.matches: at most 20 records, containing document id, contract id, version, original filename and creation time
- duplicate_check.truncated: whether more than 20 matches exist
- duplicate_check.automatic_merge: always false

SHA-256 equality identifies byte-identical content only. It does not establish that two records have the same legal purpose, record class, retention rule or authority. A user must review any matches before deciding whether to upload.

## Tests

- SQLite: exact same-company match, no mutation during preflight, and no cross-tenant information disclosure.
- PostgreSQL 16 integration: same-company exact match, no results in a second company using the same bytes, and verification of the lookup index after migration 043.
- SQLite initialization test: verifies the matching index is present.
- Existing upload/idempotency behavior remains unchanged; upload responses do not include dynamic duplicate evidence.

## Limitations

This Candidate does not implement perceptual/near-duplicate matching, OCR, language-aware full-text indexing, semantic search, batch import, malware scanning, automatic classification or insurance-domain records. Those are separate backlog items and require their own threat model, schema, policy and acceptance tests.

## Release state

This is a stacked Candidate140 branch based on Candidate139. It must pass all exact-head CI jobs before being accepted. It is not merged into main and is not a production release.

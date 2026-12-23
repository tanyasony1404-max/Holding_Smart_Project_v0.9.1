# Candidate142 — Safe ZIP contract-document preview and import — 2026-12-24

## Scope

Candidate142 extends the existing contract attachment area only. It accepts one ZIP archive that contains ordinary supported contract-document files. It is not a general ZIP extractor, migration engine, OCR service or universal document repository.

## API contract

Endpoint:

POST /api/contracts/{contract_id}/documents/archive-import?company_id=...

Multipart form field: archive

Required header: Idempotency-Key (16–128 characters).

### Preview (default)

Omit confirm or set confirm=false.

The endpoint authenticates and validates company access, reads the compressed archive in memory, inspects every entry, validates each extracted document and returns a preview. It does not create document rows, encrypted objects, write intents or mutation audit events. Response includes:

- archive_sha256, archive_size_bytes, archive_id
- preflight_only=true, confirm_required=true, stored=0
- ready_files and rejected_files
- each entry's archive_path, safe display filename, size, SHA-256, media type and status
- company-scoped exact duplicate evidence and duplicate index within the same archive
- automatic_merge=false

Unsupported/invalid document entries are reported as rejected. A ZIP with rejected entries cannot be confirmed; the user must produce a clean archive.

### Confirmed import

After a human reviews the preflight, use the same archive bytes and Idempotency-Key with confirm=true.

The endpoint re-validates the archive and persists each accepted entry via the established AES-GCM encrypted object store and durable document_write_intents flow. Each entry receives a deterministic idempotency key based on the provided archive key and entry index.

- HTTP 201: all entries newly created (possibly a mix of replay + new on recovery).
- HTTP 200: all entries replayed.
- HTTP 207: at least one entry failed after some entries may already have committed.
- HTTP 500 may also occur after earlier entries committed. A server error is not proof of full rollback.

On partial/error recovery, retry using the exact same ZIP bytes and same Idempotency-Key. Previously committed entries replay without creating duplicates; failed entries are retried. Each file is separately committed. There is no transaction spanning the entire ZIP and filesystem. No document is automatically merged, replaced or deleted.

## ZIP safety controls

- Compressed archive size at most 50 MiB.
- At most 100 central-directory entries, including directories.
- At most 20 regular document entries.
- At most 10 MiB uncompressed per document.
- At most 50 MiB total uncompressed document content.
- Maximum declared expansion ratio 200:1 per file.
- Supported ZIP compression methods only: STORED, DEFLATED, BZIP2 and LZMA.
- Encrypted ZIP entries are rejected.
- Absolute paths, drive/ADS colon, backslashes, NUL, empty/dot/dot-dot path components, duplicate normalized/case-folded paths, symlinks and special filesystem entries are rejected.
- Directory entries are never extracted. Files are read directly in memory; no archive path is used as an on-disk path.
- Each document is checked with the same filename extension and magic/signature allow-list as ordinary contract uploads (PDF, DOCX, XLSX, PNG, JPEG).
- The existing company authorization and current-contract-version rules remain in force.

## Security and retention boundaries

Original archive bytes are never stored as an archive object by this Candidate. Only individual, approved contract-document entries are committed through the existing document ledger. The ZIP path is preview/response metadata; stored document objects continue to use server-generated opaque keys and authenticated encryption. The source bytes are not written into a temporary extraction directory.

This feature does not perform antivirus/malware scanning. File signature checks are not malware detection. It does not implement OCR, content-text extraction, FTS/semantic search, batch Excel/CSV import, a general import-batch reconciliation ledger, legal hold, or non-contract business-object linking.

## Tests

- Preview does not create document write intents.
- Existing and within-archive exact duplicates are reported, not merged.
- Confirmed import creates independent attachments and supports idempotent replay.
- Invalid document entry prevents all writes.
- ZIP path traversal and symlink entries are rejected.
- Entry count, expansion ratio, compressed-size and per-file size bounds are enforced.
- Corrupt ZIP, duplicate paths, unsupported compression and wrong extension are rejected.
- Partial commit and same-key/same-byte retry preserve completed items and complete failed items.
- PostgreSQL 16 integration and authenticated Chromium UI E2E are required before acceptance.

## Release state

Candidate142 is a draft stacked on Candidate141's tested PR/documentation head. Exact-head CI, manual UAT and review are required; no production readiness or certification is claimed.

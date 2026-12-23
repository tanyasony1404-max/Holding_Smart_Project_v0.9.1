# Candidate141 — Batch contract document upload — 2026-12-24

## Scope

Candidate141 extends the existing encrypted contract-document service. It does not create a second storage mechanism or weaken the existing document write-intent ledger.

## API

POST /api/contracts/{contract_id}/documents/batch?company_id=...

Required header: Idempotency-Key (16–128 characters).

Multipart field: files (1–20 files).

Limits:
- Maximum 20 files per request.
- Maximum 10 MiB per file (same allow-list/signature validation as single upload).
- Maximum 50 MiB aggregate per batch.
- File names are normalized by the existing safe-name validator.
- Role: specialist or higher in the target company.

## Read-only batch preflight

Set preflight_only=true:

POST /api/contracts/{contract_id}/documents/batch?company_id=...&preflight_only=true

The endpoint validates every file before any write, returns SHA-256 evidence for exact matches already stored in the company, and marks repeated byte-identical entries within the submitted batch using batch_duplicate_of. It stores zero bytes and returns automatic_merge=false. This gives the caller a chance to review duplicate evidence before deciding to submit the batch.

## Upload and retry semantics

The default mode:
- Validates the entire payload before the first write. Empty, unsupported, malformed or oversized payloads fail the request without creating any document.
- Uses the existing encrypted document store and creates one durable document_write_intent per file.
- Derives a deterministic per-file idempotency key from the batch Idempotency-Key and zero-based file index. Retrying must use the same batch key, file order and exact bytes.
- Returns each item separately as created, replayed or failed.
- Returns HTTP 201 if all items are newly created, HTTP 200 if every item was a replay, and HTTP 207 if one or more item writes failed after processing began.
- On HTTP 207, successful items remain safely committed; retry with the same batch key and exact input to replay successes and retry failed items.
- If the secondary duplicate-evidence lookup fails after a successful commit, the item remains created/replayed and duplicate_check.status is not_checked; it is not misreported as a failed write.
- An unexpected database/storage exception can still return HTTP 500 after earlier items have committed. HTTP 500 is not proof of a batch rollback; retry with the same key, file order and exact bytes.
- Reports exact SHA-256 matches after each persisted item for review; no item is automatically merged, replaced or deleted.

The batch is not a single atomic transaction across the filesystem and database. This is deliberate and is stated in the response as atomic=false. Each file continues to use the established intent/reconciliation state machine. A caller must not assume that a 207 response means nothing was saved. An unexpected 500 can also occur after an earlier item committed; retry the same batch key, file order and bytes rather than generating a new key. A post-commit duplicate-evidence lookup failure is reported as not_checked and does not turn a committed item into a failed item.

## Persian UI behavior

The contract document form accepts multiple selected files. When more than one file is selected, the UI:
- hashes the exact bytes of each selected file with SHA-256 and includes those hashes in the pending-operation fingerprint;
- creates one stable browser-side Idempotency-Key and sends the same key for preflight and final upload;
- displays a human confirmation if exact matches exist in the tenant or inside the selected batch;
- does not upload after the user dismisses the confirmation;
- displays per-item success/failure counts and preserves the key after partial failure so an exact retry can replay committed items.

Single-file selection retains the existing single-upload path. A browser reload can require the user to reselect the files; the persisted pending key is only reusable when the same file descriptors and exact content are selected again.

## Tests added

SQLite:
- Read-only preflight leaves storage and document metadata unchanged.
- Identifies repeated byte-identical files inside the submitted batch.
- Bounded upload creates separate records and reports duplicate evidence without merging.
- Same key/order/content replays the same document IDs without a second write.
- Reusing the batch key with changed bytes returns per-file conflict and HTTP 207 while preserving already committed records.
- Invalid second file rejects the complete payload before any write.
- More than 20 files is rejected before storage.
- Aggregate size above 50 MiB is rejected before storage.

PostgreSQL 16:
- Batch preflight returns no storage writes and detects in-batch duplicates.
- Batch upload creates independent records, the company-scoped SHA index supplies exact-match evidence, and retry replays the same IDs.

## Limits and not claimed

This is bounded multi-file upload, not a ZIP/package import wizard or enterprise migration system. There is no row-level import mapping/reconciliation ledger, OCR, extracted-text FTS, semantic/perceptual duplicate matching, malware quarantine, automatic classification or insurance-domain processing. These remain separate requirements.

## Release state

Candidate141 is a stacked draft based on Candidate140. It is not merged into main or a production release. Exact-head CI and review are required before acceptance.

## Persian dashboard UI

The contract document panel now accepts multi-file selection through the existing RTL Persian form. For a multi-file selection, the browser calculates local SHA-256 fingerprints to produce a stable batch idempotency key, calls the read-only preflight endpoint, displays a confirmation dialog when exact duplicates exist, and submits the batch only after confirmation. The result summary separates created, replayed and failed items and keeps the selected files/idempotency key available after partial results. Single-file selection retains the legacy single-upload API. Browser E2E drives the same form and asserts preflight, confirmation, consistent idempotency key, upload and list refresh.


## Browser test environment

The Playwright test harness supports optional HOLDING_SMART_CHROMIUM_EXECUTABLE for environments that provide a system Chromium executable. When absent, CI uses Playwright's managed Chromium. This changes only the test harness and does not configure the production application browser.

# Candidate142 — Controlled Supplier CSV Import

## Scope and status

Candidate142 implements the first bounded slice of the SMART MASTER migration requirement: supplier master data CSV preview, immutable import batches, tenant isolation, encrypted source/row retention, row-level validation, duplicate classification, explicit human decisions and an auditable commit.

This does not implement Excel/XLSX, ZIP packages, bulk contract imports, insurance/property/claims data or a general-purpose ETL engine. Only the suppliers entity is enabled in this candidate.

## API

All endpoints are under /api/imports and require a company specialist-or-higher membership when authentication is enforced. PostgreSQL always requires authenticated tenant context.

1. POST /api/imports/supplier-csv?company_id={company} — multipart field file; returns a new preview batch. No supplier is created.
2. GET /api/imports/batches/{batch_id}?company_id={company} — returns preview, latest decisions and terminal results.
3. GET /api/imports/batches/{batch_id}/source.csv?company_id={company} — decrypts and returns the original uploaded CSV within its tenant.
4. POST /api/imports/batches/{batch_id}/decisions?company_id={company} — appends explicit decisions for duplicate rows.
5. POST /api/imports/batches/{batch_id}/commit?company_id={company} — commits valid rows and records per-row results.
6. POST /api/imports/batches/{batch_id}/cancel?company_id={company} — appends a terminal cancellation event. It does not erase the batch.

## Input contract

- Only .csv files encoded as UTF-8 or UTF-8 with BOM.
- Maximum file size: 2 MiB.
- Maximum physical data row position: 500 rows after the header.
- Required columns: supplier_code, name.
- Optional columns: national_id, contact_name, email, phone.
- Persian column aliases are supported for supplier code, name, national ID, contact, email and phone.
- Unknown or duplicate normalized headers are rejected before creating a batch.
- CSV import validates against the existing SupplierCreate schema and additional email/formula-safe input checks.
- The upload filename is reduced to a printable basename; client path components are not retained.

## Duplicate policy

- supplier_code within the same company is a hard exact-key conflict. The only allowed decision is skip.
- A matching non-empty national_id is a possible duplicate, not proof that two supplier records are the same. A reviewer must explicitly choose create or skip.
- Repeated supplier codes or national IDs inside the submitted batch are shown with source row references.
- Existing records are never updated or merged by this import workflow.
- No row with a validation error can be force-created.

## Encryption and provenance

- The exact uploaded CSV bytes are encrypted with AES-256-GCM using the existing HOLDING_SMART_DOCUMENT_KEY. The source ciphertext, SHA-256, byte length, safe filename and creation actor are retained in an immutable batch record.
- Each parsed row payload (raw and normalized values) is separately encrypted with the same key and associated data bound to company, batch and row number.
- The source file can be downloaded only after company authorization.
- The original CSV is not stored in plaintext in the database.
- Losing the document key makes both imported source files and row payloads unreadable. Back up the key with the database and encrypted document store.
- Append-only DB triggers prevent update/delete of batch, row, decision, result and terminal event records. Application audit events are written in the same transaction as the corresponding state change.

## Commit and recovery semantics

- Preview is read-only with respect to the supplier catalog.
- Non-duplicate valid rows are eligible for create on commit.
- Duplicate rows require a decision first. Decisions are append-only and may be superseded with a higher revision before commit.
- A batch can be committed or cancelled once. A repeated commit returns the persisted result without creating suppliers again.
- Each supplier insert is protected by a savepoint. If a supplier code is claimed by another transaction after preview, that row is reported as failed/supplier_code_conflict; other rows can still commit.
- Result outcomes: created, skipped, invalid, failed.
- HTTP 201: at least one row was created and no row-level race failure occurred.
- HTTP 200: no supplier was newly created, or a terminal commit is replayed.
- HTTP 207: one or more row-level unique-code races failed while other row outcomes remain committed.
- A 207 does not mean rollback. Inspect the batch result table and retry only by using the existing terminal batch result; do not create a second batch blindly.

## PostgreSQL and SQLite

- SQLite creates the same append-only tables and triggers during application initialization.
- PostgreSQL migration 044_controlled_supplier_csv_import.sql creates the tables, company-scoped indexes, FORCE RLS policies and immutable-ledger triggers.
- The API role receives SELECT/INSERT only on import ledger tables; UPDATE/DELETE are revoked.
- suppliers(company_id,national_id) is indexed for tenant-scoped possible-duplicate checks.
- No migration rewrites prior supplier records.

## Acceptance checks

- Preview creates one batch plus one immutable row per non-empty CSV data row and zero supplier records.
- Preview source file and each row payload are unreadable as plaintext in the database.
- Wrong-company users cannot read batch, row, decisions, results or source.
- Exact supplier-code duplicates cannot be force-created.
- National-ID duplicates require an explicit reviewer decision.
- Batch commit is terminal and replay-safe.
- Unique-code race at commit is isolated to the conflicting row.
- SQLite and PostgreSQL use equivalent API behavior and immutable ledger guarantees.

## Explicit non-scope

XLSX/XLS, ZIP, CSV-to-contract import, schema/column mapping UI, dry-run reconciliation across arbitrary entity types, bulk export/import UI, OCR, malware scanning, semantic duplicate matching, automatic field extraction and production UAT remain open.
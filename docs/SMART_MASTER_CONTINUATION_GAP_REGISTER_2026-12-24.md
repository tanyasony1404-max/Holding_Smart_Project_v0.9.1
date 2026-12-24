# SMART MASTER Continuation — Scope, Evidence and Gap Register — 2026-12-24

## 1. Verified project baseline

Repository: tanyasony1404-max/Holding_Smart_Project_v0.9.1

Candidate139 accepted test head: f30669f9f908c58350ae04a9904d2c59b08acf4a. Candidate140 exact tested base: 287a8d5f22b1ea50ede53d8392fd9bb6e1a85711.

Candidate139 PR #154 and Candidate140 PR #155 are Draft/Open/Unmerged; main remains unchanged. Candidate141 is a separate stacked branch based on the exact Candidate140 test head.

The current product source and requirements register describe a modular-monolith web application for holding-company contracts and commercial affairs. The current source includes contract templates/creation/version snapshots, approval and signature evidence, archive gates, amendments, obligations/assignments/requests, encrypted contract documents, suppliers, RFQs, quotations, purchase orders, receiving/quality checks, returns, inventory and reports.

Technology currently evidenced: Python 3.11+ / FastAPI, static Persian RTL JavaScript UI, SQLite for single-device development/portable mode, PostgreSQL 16 as the multi-user target, versioned SQL migrations, AES-GCM encrypted document objects, durable document write intents and a reconciliation worker.

## 2. Domain-boundary reconciliation

The new SMART MASTER message requests data for insured parties, properties, projects, policies, endorsements, claims, finance and marketing. The current 15-item master-requirements register and active codebase do not define or implement those entities as an insurance product. The current product baseline remains contracts and commercial affairs for a holding.

Implementation policy for the continuation:

- Preserve contracts and commercial affairs as the active core.
- Treat the newly named insurance/asset/claims capabilities as a separately requested bounded-context extension, not as fields silently added to contracts, suppliers or purchase orders.
- Do not merge independent records by similarity or infer relationships from names alone.
- Keep the extension in the requirements/gap register until its entity ownership, company boundaries, legal roles, lifecycle states, retention rules, accounting relationships and approval matrix are specified. The requested entity families are recorded; no insurance schema or legal workflow is claimed as implemented.
- Common platform capabilities (document protection, audit, tenant authorization, search infrastructure, import validation and reporting) can be shared through explicit interfaces.

This separation prevents insurance claim/payment data, property ownership and policyholder identity from being incorrectly represented as contract or procurement data.

## 3. Current document-management evidence

Implemented in the current source:

- Single-file contract attachment upload with a 10 MiB per-file limit and PDF, DOCX, XLSX, PNG and JPEG type validation.
- AES-256-GCM authenticated encryption for stored objects.
- SHA-256 plaintext integrity metadata and encrypted-object hashes in the write-intent/reconciliation path.
- Attachment pinned to an exact contract version; immutable document metadata and guarded archive interactions.
- Durable write intents, lease-fenced reconciliation and append-only retention review evidence.
- Candidate140 adds a read-only exact SHA-256 duplicate preflight scoped to the current company, backed by migration 043 / a matching SQLite index. It never merges or deletes records and does not change upload idempotency responses.
- Candidate141 adds bounded multi-file contract attachment upload (1–20 files, 10 MiB each, 50 MiB aggregate), read-only batch preflight, one durable write intent per file, per-file idempotency derived from a batch key and index, and separate created/replayed/failed results. HTTP 207 can mean some items are already committed; retries must use the same key, order and bytes. No automatic merge/delete occurs.
- Candidate142 / PR #157 adds a supplier-only CSV migration slice: UTF-8/UTF-8-BOM, 2 MiB / 500-row limits, read-only preview, encrypted original and row payloads, immutable batch/decision/result/event ledgers, exact supplier-code conflict and human national-ID duplicate decision, row-level commit, tenant-scoped original-source download and cancel. PostgreSQL migration 044 adds FORCE RLS and minimum app privileges. Exact CI #1614 passed all four jobs on head 0dabb6727c33968912f8978f272db97f041f8eab. This does not implement Excel/XLSX, ZIP or cross-domain import/reconciliation.

Not implemented or not evidenced by the current source:

- OCR engine or OCR job queue for Persian/English.
- Full-text search over file contents, FTS/GIN search index or semantic/vector search.
- Perceptual/near-duplicate detection; Candidate140 only identifies byte-identical files by SHA-256.
- ZIP/package ingestion and bulk migration wizard with source mapping/reconciliation.
- Malware scanning/quarantine integration.
- Automated document type classification, entity extraction, tags and human-reviewed OCR correction provenance.
- General archive entities linking the same document to multiple authorized business objects outside contract attachments.

These are explicit follow-up work items, not assumed capabilities.

## 4. Data search and migration gaps

Current reports include CSV/Excel-oriented exports, but the requirements register classifies replacement/integration of existing file and spreadsheet stores as partial. No complete source-to-target mapping, import preview, dry-run, row-level rejection file, reconciliation ledger or rollback evidence has been established.

Before bulk imports, the platform needs an import batch ledger with source-file hash, source system, tenant, mapping version, row-level validation state, idempotency key, duplicate candidates, approved resolution and immutable audit. Import must never silently update or merge existing independent entities.

Persian/English search requires a normalized search representation (for example Persian/Arabic Yeh and Kaf normalization, diacritic handling and token-boundary tests) while preserving original content. Any normalization must be versioned and must not overwrite original documents or names.

## 5. Security, operations and standards gaps

The source contains tenant authorization and PostgreSQL RLS, role-controlled workflows, append-only audit/approval ledgers, authenticated encrypted documents, session controls, security headers and archive gates. Candidate139 CI #1451, Candidate140 CI #1475 and Candidate141 CI #1528 passed all four jobs on their recorded exact tested heads. This is limited engineering evidence, not an independent security assessment or production approval.

Still open for a production deployment:

- SSO/MFA and organization identity lifecycle.
- Deployment TLS, secure secret/KMS management and documented key rotation/recovery.
- Independent SAST/DAST, dependency/supply-chain assessment, threat-model review and penetration test.
- SBOM and release provenance evidence for the final signed distribution.
- WORM/off-host audit retention and incident detection/response exercises.
- Backup/restore and DR test against the intended production topology, not only CI database backup/restore.
- Load/soak/concurrency tests against an approved profile for 20+ companies and 500+ users.
- Manual UAT, keyboard/screen-reader/contrast assessment and release owner sign-off.
- Final legal decisions for data residency, retention/legal hold, privacy roles, contract signature authority and procurement thresholds.

The versioned standards register currently records 36 standards, 21 control families, 10 decision records and 9 release gates. This is an implementation/control register, not a declaration of conformance or certification.

SEO is not imposed on the authenticated internal application. If a public marketing website is commissioned, its public routes, sitemap, robots, canonical metadata, structured data and Core Web Vitals will be handled as a separate public-site scope. Private records, APIs and authenticated application routes must remain non-indexable.

## 6. Requirements evidence distribution at this checkpoint

The checked-in master register contains 18 master requirements:

- 6 are marked CI_VERIFIED_LIMITED (33.3% by item count).
- 7 are marked PARTIAL (38.9%).
- 2 are GOVERNANCE (11.1%).
- 1 is TARGET_ONLY (5.6%).
- 1 is OWNER_DECISION_REQUIRED (5.6%).
- 1 is NOT_IMPLEMENTED (5.6%).

These are status proportions by requirement count, not a weighted project-completion percentage and not evidence that the whole product is complete.

The indexed source list contains 13 entries: 10 are marked full-text reviewed (76.9% of the indexed list); 1 stored conversation ZIP is not fully content-retrieved and 2 standalone master prompt/command files were not found in the prior search. Therefore a complete audit of every historical conversation/reference prompt is not claimed.

The UAT registry contains 13 scenarios: 5 CI_VERIFIED_LIMITED, 4 PARTIAL, 1 TARGET_ONLY, 2 NOT_IMPLEMENTED (OCR/ML and insurance bounded context), and 1 OWNER_DECISION_REQUIRED (production release gate). Candidate141 batch upload has SQLite and PostgreSQL integration coverage and passed exact-head CI #1528 on code/test head 3df9655f2cf07aaaf2acbbad1b7b94308a9bed72 (four jobs). Linux/SQLite: 336 passed, 60 skipped, 1 warning; PostgreSQL 16, authenticated Chromium E2E and Windows Portable/installer also passed. Windows also verified the default Candidate141 install path and 1,512 SHA-256 entries. Manual UAT and independent review remain pending. Candidate142 Supplier CSV import passed exact-head CI #1614 on 0dabb6727c33968912f8978f272db97f041f8eab (four jobs): Linux/SQLite and Windows each 341 passed, 61 skipped, 1 warning; PostgreSQL16, authenticated Chromium CSV preview/decision/source download/cancel, Windows Portable and Candidate142 installer path with 1,512 SHA-256 checks passed. MR-017 and UAT-DATA-IMPORT-RECONCILIATION remain PARTIAL; manual UAT, XLSX/ZIP, generic mapping/reconciliation and owner approval remain open.

## 7. Priority continuation plan

1. Preserve Candidate140 exact duplicate preflight CI #1475 evidence; its PR remains unmerged pending review.
2. Preserve Candidate141 exact-head CI #1528 and Candidate142 exact-head CI #1614 evidence; complete manual UAT/review. Then extend the supplier-only CSV slice to XLSX/ZIP and approved field mapping/dry-run reconciliation, with immutable import batches, tenant isolation, row-level failures and explicit duplicate resolution—without automatic record merging.
3. Build OCR as an asynchronous, optional worker. First supported pipeline should preserve original bytes and record engine/version/language/confidence; Persian and English extraction must be separately tested; low-confidence output must require human review. Isolate the OCR process from the API and network by default.
4. Add tenant-scoped full-text search over approved extracted content, starting with normalized Persian/English text. Verify SQLite and PostgreSQL behavior, query limits and no cross-tenant leakage.
5. Formalize the insurance/asset/claims bounded context in a separate domain model and acceptance matrix before migration or workflow implementation.
6. Close production gates: SSO/MFA, TLS, secrets, SBOM, independent security review, monitoring, restore/DR, performance, accessibility and UAT.
7. Reconcile all reference prompts when the conversation ZIP and standalone master prompt/command sources can actually be retrieved.

## 8. Evidence discipline

- A feature is Implemented when source code exists.
- It is Tested only for the specific test command and environment that passed.
- CI success applies to the exact commit and jobs shown in its run; it does not prove production readiness.
- Verified, Independently Assessed and Certified require separate evidence and must not be inferred from CI.
- No overall weighted completion percentage is asserted until a scope-approved WBS and weights exist.
- GO-LIVE remains NO-GO for the intended multi-company, 500+ user production deployment.

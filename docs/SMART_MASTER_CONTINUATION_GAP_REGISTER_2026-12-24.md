# SMART MASTER Continuation — Scope, Evidence and Gap Register — 2026-12-24

## 1. Verified project baseline

Repository: tanyasony1404-max/Holding_Smart_Project_v0.9.1

Candidate139 accepted test head: f30669f9f908c58350ae04a9904d2c59b08acf4a. Candidate140 exact tested base: 287a8d5f22b1ea50ede53d8392fd9bb6e1a85711.

Candidate139 PR #154, Candidate140 PR #155 and Candidate141 PR #156 are Draft/Open/Unmerged; main remains unchanged. Candidate142 is a separate stacked branch based on Candidate141's current documentation head and is not yet merged.

The current product source and requirements register describe a modular-monolith web application for holding-company contracts and commercial affairs. The current source includes contract templates/creation/version snapshots, approval and signature evidence, archive gates, amendments, obligations/assignments/requests, encrypted contract documents, suppliers, RFQs, quotations, purchase orders, receiving/quality checks, returns, inventory and reports.

Technology currently evidenced: Python 3.11+ / FastAPI, static Persian RTL JavaScript UI, SQLite for single-device development/portable mode, PostgreSQL 16 as the multi-user target, versioned SQL migrations, AES-GCM encrypted document objects, durable document write intents and a reconciliation worker.

## 2. Domain-boundary reconciliation

The new SMART MASTER message requests data for insured parties, properties, projects, policies, endorsements, claims, finance and marketing. The current 18-item master-requirements register and active codebase do not define or implement those entities as an insurance product. The current product baseline remains contracts and commercial affairs for a holding.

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
- Candidate142 adds a read-only in-memory ZIP preflight and explicit-confirmation import for contract attachments only. It enforces compressed-size, entry-count, per-file/aggregate uncompressed-size, compression-ratio, compression-method, path traversal, symlink/special-file, duplicate-path and signature/extension checks. On confirmation each file is committed with the existing encrypted store and its own write-intent/idempotency key. Preview performs no document writes; invalid entries block confirmation; partial commits are not atomic and require same-ZIP/same-key retry.

Not implemented or not evidenced by the current source:

- OCR engine or OCR job queue for Persian/English.
- Full-text search over file contents, FTS/GIN search index or semantic/vector search.
- Perceptual/near-duplicate detection; Candidate140 only identifies byte-identical files by SHA-256.
- General ZIP package ingestion and bulk migration wizard with source mapping/reconciliation outside contract attachments. Candidate142 only handles a bounded ZIP containing contract attachment files; it is not a data migration wizard and it does not implement source mapping/reconciliation.
- Malware scanning/quarantine remains absent; magic-byte and extension validation is not malware detection.
- Automated document type classification, entity extraction, tags and human-reviewed OCR correction provenance.
- General archive entities linking the same document to multiple authorized business objects outside contract attachments.

These are explicit follow-up work items, not assumed capabilities.

## 4. Data search and migration gaps

Current reports include CSV/Excel-oriented exports, but the requirements register classifies replacement/integration of existing file and spreadsheet stores as partial. No complete source-to-target mapping, import preview, dry-run, row-level rejection file, reconciliation ledger or rollback evidence has been established.

Before bulk imports, the platform needs an import batch ledger with source-file hash, source system, tenant, mapping version, row-level validation state, idempotency key, duplicate candidates, approved resolution and immutable audit. Import must never silently update or merge existing independent entities.

Persian/English search requires a normalized search representation (for example Persian/Arabic Yeh and Kaf normalization, diacritic handling and token-boundary tests) while preserving original content. Any normalization must be versioned and must not overwrite original documents or names.

## 5. Security, operations and standards gaps

The source contains tenant authorization and PostgreSQL RLS, role-controlled workflows, append-only audit/approval ledgers, authenticated encrypted documents, session controls, security headers and archive gates. Candidate139 CI #1451, Candidate140 CI #1475 and Candidate141 CI #1528 passed all four jobs on their recorded exact tested heads. Candidate142 ZIP import code is not yet CI-verified. This is limited engineering evidence, not an independent security assessment or production approval.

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

The UAT registry contains 14 scenarios: 5 CI_VERIFIED_LIMITED, 5 PARTIAL, 1 TARGET_ONLY, 2 NOT_IMPLEMENTED (OCR/ML and insurance bounded context), and 1 OWNER_DECISION_REQUIRED (production release gate). Candidate141 batch upload passed exact-head CI #1528 on code/test head 3df9655f2cf07aaaf2acbbad1b7b94308a9bed72. Candidate142 ZIP preview/import is under development and its exact-head CI is pending; the test plan includes SQLite, PostgreSQL 16, authenticated Chromium cancel/confirm E2E, and Windows Portable/installer smoke. Manual UAT and independent review remain pending.

## 7. Priority continuation plan

1. Complete manual UAT and review for Candidate141 batch contract-document upload; PR #156 remains Draft/Open/Unmerged.
2. Close Candidate142 safe ZIP preview/import with exact-head CI across SQLite, PostgreSQL16, Chromium, and Windows Portable/installer, then complete manual UAT and security review. Candidate142 is limited to contract attachments; no generic archive/Excel data migration is implied.
3. Build a separate import-batch ledger and Excel/CSV/ZIP data migration workflow with immutable source hashes, versioned mappings, dry-run, row-level errors, tenant scope, reconciliation, approved conflict resolution and rollback evidence—without automatic record merging.
4. Build OCR as an asynchronous, optional worker. First supported pipeline should preserve original bytes and record engine/version/language/confidence; Persian and English extraction must be separately tested; low-confidence output must require human review. Isolate the OCR process from the API and network by default.
5. Add tenant-scoped full-text search over approved extracted content, starting with normalized Persian/English text. Verify SQLite and PostgreSQL behavior, query limits and no cross-tenant leakage.
6. Formalize the insurance/asset/claims bounded context in a separate domain model and acceptance matrix before migration or workflow implementation.
7. Close production gates: SSO/MFA, TLS, secrets, SBOM, independent security review, monitoring, restore/DR, performance, accessibility and UAT.
8. Reconcile all reference prompts when the conversation ZIP and standalone master prompt/command sources can actually be retrieved.

## 8. Evidence discipline

- A feature is Implemented when source code exists.
- It is Tested only for the specific test command and environment that passed.
- CI success applies to the exact commit and jobs shown in its run; it does not prove production readiness.
- Verified, Independently Assessed and Certified require separate evidence and must not be inferred from CI.
- No overall weighted completion percentage is asserted until a scope-approved WBS and weights exist.
- GO-LIVE remains NO-GO for the intended multi-company, 500+ user production deployment.

## 9. Verified continuation addendum — Candidate143 accepted / Candidate144 in development — 2026-12-24

Candidate143 ZIP preview-to-confirmation hardening passed exact-head CI run #1635 on commit `c0f1d0300c8fdb89be31b6666f716001cf9b5c25`. All four jobs succeeded: Linux/SQLite plus Docker PostgreSQL smoke, PostgreSQL 16 integration, Chromium E2E and Windows Portable/installer smoke. PR #158 remains Draft/Open/Unmerged and targets the separate Candidate142 ZIP branch; no merge to main is claimed.

Candidate143 requires a signed 15-minute HMAC preview token bound to company, contract/version, exact ZIP filename/bytes/hash, Idempotency-Key and authenticated actor. Confirmation without the preview proof is rejected. Token parsing is bounded and strict. This closes the preview-to-confirmation substitution gap; it is not malware scanning.

Candidate144 adds a durable tenant-scoped extraction provenance queue and manager review boundary:
- Jobs are pinned to the exact contract document and source SHA-256.
- Queue requests use an idempotency key and Persian/English language selection.
- Worker claims have leases and attempt counts; stale workers cannot commit after lease reassignment.
- Results preserve engine version, confidence, page count, plaintext SHA-256, requester/reviewer and review outcome.
- Raw and reviewed text are AES-256-GCM encrypted at rest with job-specific associated data. Original encrypted files remain unchanged.
- Only explicitly approved reviewed text is made available to a later search/index workflow.
- SQLite triggers and PostgreSQL migration 045 enforce state, identity, review and tenant boundaries.

Candidate144 is a queue/provenance/review foundation only. It does not yet execute Tesseract, render PDFs, OCR image/PDF content, index extracted text or implement full-text/semantic search. A queued job must not be represented as a completed OCR operation. Exact-head CI for Candidate144 is pending until the final source commit is fixed.

Branch hygiene: Candidate142 has two independent candidate lines. PR #157 is supplier CSV import based on Candidate141 and introduces migration 044. Candidate143 is stacked on the separate ZIP-document-preflight branch and uses no CSV schema. Candidate144 adds migration 045 after the existing document hash migration 043; it has no schema dependency on the independent supplier CSV migration 044. Both chains require explicit review and ordered reconciliation before any merge.

Next execution order:
1. Run Candidate144 exact-head CI across Linux/SQLite, PostgreSQL 16, Chromium and Windows Portable/installer; fix failures at root cause and retest final HEAD.
2. Add the isolated OCR worker runner, external engine discovery, PDF/image page handling, process timeout/output limits and language-pack preflight. Preserve fail-closed behavior when Tesseract or the Persian/English language packs are absent.
3. Add OCR quality fixtures for Persian and English; confidence thresholds and human-review tests; prove original encrypted documents are unchanged.
4. Add tenant-scoped full-text search only over approved reviewed text, with versioned Persian/Arabic character normalization and query limits.
5. Keep malware scanning/quarantine, independent security review, load/soak, DR and manual UAT as separate production release gates.

## 10. Candidate144 exact-head CI and artifact verification — 2026-12-24

Candidate144 implementation/test head `cd3070f16766cd2224f493a11924b47c58ab1aea` passed CI #1662 on all four jobs. PostgreSQL 16 integration, Linux/SQLite full test plus Docker PostgreSQL smoke, authenticated Chromium E2E, and Windows SQLite/launcher/port auto-selection/Portable EXE outside source checkout/archive/installer all passed. PR #159 is Draft/Open/Unmerged and stacked on Candidate143; no merge to main occurred.

The source manifest has 231 entries and all 231 SHA-256 entries matched. Candidate144 Test Kit was built locally from the exact-head source bundle and Windows Portable artifact. Its SHA-256 is `7d58b0b224510e3c60fd4a5e04db59458fab822f409a36dab8c8934b6e960448`.

Candidate144 closes the queue, lease, result provenance, encrypted-at-rest derived text and human-review foundation. It still does not run Tesseract, render PDF/image pages, install Persian/English language packs, or implement FTS/semantic search. Malware scanning/quarantine is also absent. Production GO-LIVE remains NO-GO pending the wider release gates.

## 11. Candidate145.3 supplier CSV + OCR integration — 2026-12-25

Candidate145.2's exact-head CI #1709 passed all five jobs on `a7ef9e07761b002cdfb95ae28303dc10dabed58e`. Candidate145.3 now integrates the separate supplier CSV work from PR #157 (migration 044) with the OCR provenance queue (migration 045) on a dedicated branch based on Candidate145.2. The intended fresh-install order is 044 before 045; no applied migration is renamed, rewritten or renumbered.

The integrated source includes tenant-scoped encrypted supplier CSV preview/commit, append-only batch/row/decision/result/event ledgers, explicit duplicate decisions, source download/cancel, PostgreSQL FORCE RLS, and a bounded formula-injection guard covering every field including phone. A leading plus is accepted only when the remainder is valid phone syntax. Local focused integration tests and both traceability/standards validators pass. Candidate145.3 exact-head CI is pending; do not claim its integration or Windows package as release-verified until that run passes.

Migration safety: databases with migration 045 already applied but without 044 must not receive migration 044 as a late backfill. Review their actual `schema_migrations` history and prepare a separately approved forward-only migration (e.g. 046). Keep PR #157 and PR #163 unmerged; Candidate145.3 is a new isolated integration line. Supplier CSV remains limited: XLSX, generic ZIP, contract migration, cross-domain reconciliation and manual UAT are still open.

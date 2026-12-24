# Candidate144 — Document extraction provenance queue and human review — 2026-12-24

## Objective

Create a durable, tenant-scoped foundation for asynchronous Persian/English document extraction without changing the immutable encrypted source document. OCR execution and full-text search remain separate acceptance steps.

## Exact base and scope

- Base: Candidate143 exact CI-tested commit `c0f1d0300c8fdb89be31b6666f716001cf9b5c25`.
- Branch: `feature/candidate-144-document-extraction-provenance-queue-2026-12-24`.
- Database migration: `045_document_extraction_provenance_queue.sql`.
- Candidate142 Supplier CSV is a separate branch/PR (#157) and uses migration 044. Candidate144 does not depend on the CSV schema. Migration 045 is additive and follows the sorted migration runner.

## Implemented in this slice

- Tenant-scoped extraction job records pinned to the exact company, contract, contract version, document ID and immutable source SHA-256.
- Idempotent job creation per company/document/Idempotency-Key; reuse with a changed language, requester or source is rejected.
- Explicit queue state machine: QUEUED → RUNNING → REVIEW_REQUIRED or FAILED.
- Worker claim lease with bounded duration, attempt count and expired-lease reassignment. A stale worker cannot complete a job after the lease has moved.
- Persian, English and combined language specifications (`fas`, `eng`, `fas+eng`); engine identity reserved as Tesseract.
- Engine version, confidence, page count, result hash, error code, requester, reviewer and review timestamp provenance.
- Raw extraction text and approved/corrected text are AES-256-GCM encrypted at rest using the document key and job-specific associated data. SHA-256 is recorded over the plaintext bytes; the original encrypted attachment is never overwritten.
- Manager-only one-way approval/rejection. Approved text is exposed to the later search/index service only after explicit human approval.
- SQLite integrity triggers and PostgreSQL migration triggers/RLS protect tenant scope, immutable identity, state transitions, review state and deletion.
- Audit-chain entries are written for queue, claim, completion, failure and review events without logging extracted contents.

## API surface

- `POST /api/contracts/{contract_id}/documents/{document_id}/extraction-jobs?company_id=...`
- `GET /api/contracts/{contract_id}/documents/{document_id}/extraction-jobs?company_id=...`
- `GET /api/contracts/{contract_id}/documents/{document_id}/extraction-jobs/{job_id}?company_id=...`
- `POST /api/contracts/{contract_id}/documents/{document_id}/extraction-jobs/{job_id}/review?company_id=...`

Queue and read operations require specialist-level company access; review requires manager-level access. PostgreSQL worker helpers also require an authenticated specialist identity and tenant-bound context.

## Files added/changed

- `app/document_extraction.py`
- `app/main.py`
- `migrations/versions/045_document_extraction_provenance_queue.sql`
- `tests/test_document_extraction.py`
- `tests/test_postgres_integration.py`

## Test design

- Enqueue, idempotent replay and changed-payload rejection.
- Company isolation and source hash/version pinning.
- Queue claim, lease reassignment and stale-worker rejection.
- Encrypted raw/reviewed text at rest; no plaintext is persisted in the extraction table.
- Human correction/approval and one-way review decision.
- Original encrypted document remains downloadable with byte-identical content.
- PostgreSQL migration verification for RLS/FORCE RLS, policy, update/insert/delete privileges and guard triggers.

## Explicitly not implemented in Candidate144

- The external OCR process runner and executable discovery; queue/lease/result interfaces are ready for that next slice.
- PDF rendering and image ingestion into Tesseract.
- Actual OCR engine/version and Persian/English language-pack execution tests.
- Full-text or semantic search index/API and normalization versioning.
- Malware scanning/quarantine.
- Manual business UAT and independent security assessment.

A queued job is not evidence that OCR has run. A result is not searchable until manager approval. This candidate must not be described as a completed OCR or search feature.

## Candidate143 exact CI evidence

Candidate143 commit `c0f1d0300c8fdb89be31b6666f716001cf9b5c25` passed CI run #1635, all four jobs: Linux/SQLite test plus Docker/PostgreSQL smoke, PostgreSQL 16 integration, authenticated Chromium browser E2E, and Windows Portable/installer smoke. PR #158 remains Draft/Open/Unmerged; no merge to main occurred.

## Acceptance gate for Candidate144

Do not mark Candidate144 accepted until its exact final HEAD passes Linux/SQLite, PostgreSQL 16 integration, Chromium E2E and Windows Portable/installer CI. Then verify the PR head equals the exact tested commit and record CI evidence. Manual worker UAT and production OCR isolation remain separate gates.

## Exact-head CI and local Test Kit — 2026-12-24

Candidate144 implementation/test head `cd3070f16766cd2224f493a11924b47c58ab1aea` passed CI run #1662. All four jobs passed: Linux/SQLite full pytest plus Docker PostgreSQL runtime smoke, PostgreSQL 16 integration, authenticated Chromium browser E2E, and Windows SQLite/launcher/automatic free-port/Portable EXE outside the checkout/archive/guided-installer smoke.

PR #159 remains Draft/Open/Unmerged, head `cd3070f16766cd2224f493a11924b47c58ab1aea`, based on Candidate143. No merge to main is claimed. Main was `8253e844975cab34b90dc2a7732295f882aa87ce` at final check.

Artifacts from run #1662:
- Source bundle artifact: 788,747 bytes, GitHub artifact SHA-256 `74d2eaffc9ae256741888063b5749c165e424b001554bbd4aee24ff600f88f01`.
- Windows Portable artifact: 44,524,860 bytes, GitHub artifact SHA-256 `5fbce761b869f1a16358c05ce06be1c11ce913fbaf3a02eed1e10a97f82e4526`.
- Source manifest artifact: 11,995 bytes, GitHub artifact SHA-256 `8acf91ac3537667d87752b8a16513ce9d7f0c641c249b59a77fc91aea859e787`.
- Internal source manifest: 231 entries; 231/231 SHA-256 entries verified, zero missing and zero mismatch. All outer and nested ZIP CRC tests passed.
- Local Test Kit: `HoldingSmart_Candidate144_Test_Kit.zip`, 45,341,297 bytes, SHA-256 `7d58b0b224510e3c60fd4a5e04db59458fab822f409a36dab8c8934b6e960448`.

The Test Kit is a local Windows/SQLite evaluation package. Candidate144 creates and audits a QUEUED extraction job only; it does not execute Tesseract, OCR PDF/image pages, or provide full-text search. This distinction is intentional and remains an explicit next-phase scope.

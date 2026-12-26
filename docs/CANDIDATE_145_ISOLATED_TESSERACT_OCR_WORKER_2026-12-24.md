# Candidate145 — Separate Tesseract OCR worker with bounded PDF/image processing — 2026-12-24

## Base and objective

- Candidate144 base branch: `feature/candidate-144-document-extraction-provenance-queue-2026-12-24`.
- Candidate144 exact tested source/test commit: `cd3070f16766cd2224f493a11924b47c58ab1aea`.
- Candidate144 documentation/traceability continuation head: `c1277af16ad5421668d8e2b4e06623f48f22ce08`, with CI #1667 passing after the registry enum correction.
- Candidate145 branch: `feature/candidate-145-isolated-tesseract-document-ocr-worker-2026-12-24`.

The goal is to add an explicitly invoked worker process that consumes a Candidate144 QUEUED job, re-verifies and decrypts the exact immutable attachment, runs external Tesseract and (for PDF) Poppler without a shell, and writes results through the Candidate144 encrypted provenance/review ledger.

## Worker boundary

The FastAPI process does not launch Tesseract or render PDFs. The optional command is `holding-smart-document-ocr-worker` or `python -m scripts.run_document_ocr_worker`.

The worker is scoped to one company per process. It claims a queue job with a lease, renews the lease between PDF pages, and rejects stale workers. Candidate148 hardens the production worker to require a dedicated `document_ocr_worker` membership (and no other role) when authentication is enabled. The original specialist-based behavior is superseded.

## Runtime dependencies

Install the optional Python OCR extra:

```powershell
pip install -e ".[ocr]"
```

Install the external Tesseract executable with the requested traineddata packs for `eng` and `fas`. PDF processing additionally requires Poppler `pdfinfo` and `pdftoppm`. The worker probes the installed language packs before reading any source page; missing requested languages fail closed with `LANGUAGE_PACK_MISSING`.

Optional environment overrides:
- `HOLDING_SMART_TESSERACT_PATH`
- `HOLDING_SMART_PDFINFO_PATH`
- `HOLDING_SMART_PDFTOPPM_PATH`
- `TESSDATA_PREFIX`

Worker identity/environment:
- `HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID` (required)
- `HOLDING_SMART_DOCUMENT_WORKER_ID` (optional; generated if absent)
- `HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN` (required when authentication is enabled; issued by `/api/auth/login` for the dedicated service account and revalidated for every worker operation).
- `HOLDING_SMART_DOCUMENT_WORKER_USER_ID` is not an authentication credential and cannot authorize the worker by itself.
- `HOLDING_SMART_DOCUMENT_WORKER_EMAIL` is not read; the active canonical email is resolved from the database and used for audit attribution.

Provision a dedicated service identity (the account-management command prompts for the password):

```powershell
python -m scripts.manage_users --email ocr-worker@company.example --full-name "OCR Worker" --company-id company-001 --role document_ocr_worker
```

For PostgreSQL, run this command with the separate `DATABASE_PROVISIONER_URL`; never give the runtime API credentials the account-provisioner connection string.

After provisioning, obtain an active bearer access token by logging in as this dedicated account over TLS, place it in `HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN` using the host's secret manager, and do not write it into source control, logs or ordinary configuration files. Sessions expire after 12 hours and can be revoked using logout. Candidate149 documents the session-backed worker boundary in `CANDIDATE_149_OCR_WORKER_REVOCABLE_SESSION_2026-12-26.md`.

Run a single job:

```powershell
holding-smart-document-ocr-worker --once
```

Or run a polling worker:

```powershell
holding-smart-document-ocr-worker --poll-seconds 5
```

The worker logs only job ID, state and error code; it does not log extracted text or source contents. It does not accept source filenames or arbitrary shell commands from a job record.

## Bounds and fail-closed behavior

- Source document is decrypted only after a tenant-scoped lookup and SHA-256/size re-verification; the original encrypted object and metadata are never modified.
- Tesseract is invoked with an argument array, `shell=False`, explicit language, LSTM engine, TSV output, temporary working directory and per-process timeout.
- PDF requires Poppler; page count is capped at 100 and configurable lower, each page's reported geometry is checked, and `pdftoppm` renders one page at a time with a 2,800-pixel long-edge cap.
- Raster output is checked by Pillow; maximum page pixels are 8,000,000 and temporary rendered page bytes are capped.
- Tesseract TSV output is parsed into text and average word confidence. Extracted text is capped at 250,000 characters by Candidate144 before storage.
- The worker renews its 15-minute lease before each page and rejects stale worker completion.
- The raw extraction result is encrypted at rest with the domain-separated Candidate144 AES-256-GCM key. Only manager-approved corrected/reviewed text is available to later search/index logic.
- Failures are recorded using bounded codes: engine unavailable, missing language pack, PDF renderer unavailable, page limit/geometry, render failure, OCR timeout/failure, source hash mismatch or output limit.

## Tests in this candidate

- Mocked Tesseract TSV image extraction and confidence parsing.
- Mocked Poppler multi-page rendering and page count persistence.
- Missing Persian language pack fails closed.
- PDF page limit blocks rendering before Tesseract.
- External command timeout is recorded and does not leave a job in RUNNING.
- Separate CI smoke should install Tesseract, English/Persian traineddata, Poppler and run a real image/PDF integration test. Mocked command tests alone are not evidence of OCR quality.

## Security and deployment limitations

This is a separate worker process with input, page, pixel, output and time limits; it is not yet an OS/container sandbox. Poppler and Tesseract parse untrusted files. Production must run the worker under a dedicated non-administrator account, with a private restricted temporary directory, outbound network disabled, CPU/memory/disk quotas, and no access to unrelated tenant storage. The worker identity must be provisioned with the exclusive `document_ocr_worker` role in each authorized company; mixed human/service memberships are rejected. Independent review and manual UAT are still required.

No OCR quality guarantee, digital-signature validation, malware scanning/quarantine, full-text search, semantic search or production readiness is claimed by Candidate145. Malware scanning/quarantine remains a separate control before enterprise use.

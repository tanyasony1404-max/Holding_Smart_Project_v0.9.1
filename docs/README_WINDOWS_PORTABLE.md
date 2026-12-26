# Holding Smart — Candidate149 Windows portable package

This artifact is built from the Candidate149 source branch, but the Portable runtime is intentionally a **single-machine local demonstration/evaluation build**. It uses SQLite and binds only to loopback (127.0.0.1). It demonstrates the contracts and commercial workflows; it is not the multi-user PostgreSQL deployment and must not be used for confidential live organizational data.

## Start

1. Download the `holding-smart-windows-portable` artifact from the successful GitHub Actions run associated with the exact Candidate149 source commit. Use source, manifest and Windows artifacts from the same workflow run; never mix artifacts from different runs or commits.
2. Extract the complete ZIP to a folder where the current Windows user has read/execute permission.
3. Open PowerShell in the extracted folder.
4. Create the first local administrator account:

   ```powershell
   .\Provision-First-User.ps1
   ```

   The password and confirmation are typed interactively and are not command-line arguments or shell-history values. The first account receives the `senior_manager` role for local company ID `holding`. For another company ID, pass `-CompanyId`.
5. Start the application:

   ```powershell
   .\Start-HoldingSmart.ps1
   ```

   The launcher asks Windows to allocate an available localhost port and prints the exact Dashboard and API docs URLs in the PowerShell window. Open the printed Dashboard URL and sign in with the account just created. Keep the PowerShell window open while using the application. Press Ctrl+C in that window to stop it. Port selection uses an OS-assigned listening socket (port 0), so an already-used port such as 8000 does not block startup.

## Local data and keys

The launcher stores the SQLite database, document files and per-install secrets below:

```text
%LOCALAPPDATA%\HoldingSmart\
```

Back up this directory while the application is stopped. Keep both secret files with the data backup; loss of the document key makes encrypted attachments unreadable. Do not copy the secrets into Git, email or shared folders.

## Inherited supplier CSV workflow

Candidate149 inherits the bounded supplier-only CSV workflow introduced in Candidate145.3: preview before commit, encrypted retained source/row payloads, tenant-scoped append-only batch and decision records, duplicate review and explicit row-level results. On a fresh PostgreSQL installation, migration 044 precedes OCR migration 045. Do not backfill migration 044 into a database that has already recorded 045; inspect its actual migration history and use a reviewed forward-only migration instead.

## OCR worker boundary and identity hardening

The Windows Portable executable does **not** bundle Tesseract, Poppler (`pdfinfo`/`pdftoppm`), Persian/English traineddata, or the separately invoked OCR worker. OCR processing requires the source deployment, optional OCR Python dependencies, Tesseract with the required `eng` and/or `fas` language packs, and Poppler for PDF input.

Candidate148 introduced the dedicated OCR worker role. Candidate149 further requires a revocable bearer session for authenticated worker startup and revalidates the session hash in the database on every queue claim, lease renewal, pinned source-document read, completion and failure operation. A configured user ID alone is not an authentication credential. Logout, expiry or account deactivation prevents the next worker operation. The complete company-role set must remain exactly `document_ocr_worker`; audit email is resolved from the active database account.

For source-based OCR setup, use `docs/CANDIDATE_149_OCR_WORKER_REVOCABLE_SESSION_2026-12-26.md` and the main installation guide. Set `HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN` through a secret manager; do not put bearer tokens in source control, logs or ordinary configuration files. The portable EXE alone does not provide OCR processing or the separate worker.

## Scope and limitations

- This package uses one local SQLite database. It is intended for demonstration, evaluation and single-machine development.
- The package binds to localhost only; it is not exposed to the LAN.
- It does not install a Windows service, configure TLS, join organization SSO/MFA or provision PostgreSQL.
- For multiple companies and concurrent organizational users, use the PostgreSQL 16 Docker Compose deployment described in the main README, only after completing the production release gates.
- Do not use the SQLite package as a substitute for the PostgreSQL backup/restore and disaster-recovery plan.
- OCR output remains unapproved until manager review. No legal accuracy guarantee, malware scanning/quarantine or production readiness is claimed.

## Build identity

- Candidate: Candidate149 — revocable OCR worker sessions, stacked on Candidate148.
- Source branch: `feature/candidate-149-revocable-ocr-worker-session-2026-12-26`.
- Exact source commit, CI run, source bundle, source manifest, Windows portable archive and their SHA-256 values are recorded together in the Candidate149 test evidence and the Dropbox project checkpoint. Use source and Windows artifacts from the same exact workflow run; do not mix artifacts.
- The portable binary remains the single-machine SQLite localhost build described above; the OCR engine and separate worker are not bundled.

# Holding Smart — Candidate145.2 Windows portable package

This Candidate145.2 package is a self-contained **local Windows development/demo build**. It uses SQLite and binds only to loopback (127.0.0.1). It is intended for single-machine evaluation of the contracts and commercial workflows; it is not the multi-user PostgreSQL deployment and must not be used for confidential live organizational data.

## Start

1. Download the `holding-smart-windows-portable` artifact from the successful GitHub Actions run associated with the exact Candidate145.2 source commit, or use the matching Candidate145.2 Windows portable ZIP supplied with the test kit. Never mix source and Windows artifacts from different runs or commits.
2. Extract the complete ZIP to a folder where the current Windows user has read/execute permission.
3. Open PowerShell in the extracted folder.
4. Create the first local administrator account by running:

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

## OCR worker boundary

The Windows portable executable does **not** bundle Tesseract, Poppler (`pdfinfo`/`pdftoppm`), Persian/English traineddata, or the separately invoked OCR worker. The OCR worker source and its Candidate145.1 CLI hardening are included in the source bundle; the Candidate145.2 changes add migration-catalog history validation and canonical Base64URL validation for signed ZIP preview tokens. To run it from a source checkout, install `pip install -e ".[ocr]"`, install Tesseract with the requested `eng` and/or `fas` language packs, and install Poppler for PDF input. Follow `docs/CANDIDATE_145_ISOLATED_TESSERACT_OCR_WORKER_2026-12-24.md` for worker identity, environment variables and command usage. The portable EXE alone does not provide OCR processing.

## Scope and limitations

- This package uses one local SQLite database. It is intended for demonstration, evaluation and single-machine development.
- The package binds to localhost only; it is not exposed to the LAN.
- It does not install a Windows service, configure TLS, join organization SSO/MFA or provision PostgreSQL.
- For multiple companies and concurrent organizational users, use the PostgreSQL 16 Docker Compose deployment described in the main README, after completing the production release gates.
- Do not use the SQLite package as a substitute for the PostgreSQL backup/restore and disaster-recovery plan.
- OCR output remains unapproved until manager review. No legal accuracy guarantee, malware scanning/quarantine or production readiness is claimed.

## Build identity

- Candidate: Candidate145.2 — migration-catalog protection and canonical ZIP preview token validation, stacked on Candidate145.1 OCR worker CLI exit-status and polling-backoff hardening.
- The exact source commit, CI run identifier, source bundle, Windows portable archive and their SHA-256 values are recorded together in the delivery/handover record. Use source and Windows artifacts from the same workflow run; do not mix artifacts from different runs.
- The portable binary remains the single-machine SQLite localhost build described above; the OCR engine and separate worker are not bundled.

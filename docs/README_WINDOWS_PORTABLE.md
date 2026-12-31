# Holding Smart — Candidate169 Windows portable package

This package is a CI-generated Candidate169 Windows Portable build. Its authoritative source revision, workflow run number, and artifact IDs are the metadata of the exact GitHub Actions run that produced this ZIP. Keep the source bundle, source manifest, and Windows Portable artifact from that same run together; never mix artifacts from different runs or commits. The package itself is not a substitute for the run's CI result or its source manifest.

The Portable runtime is a **single-machine local demonstration/evaluation build**. It uses SQLite and binds only to loopback (`127.0.0.1`). It demonstrates the contracts and commercial workflows. It is not the multi-user PostgreSQL deployment and must not be used for confidential live organizational data.

## Start the application

1. Extract the complete ZIP to a writable folder for the current Windows user. Do not extract only `HoldingSmart.exe`; the `_internal` directory and PowerShell scripts are required.
2. Open PowerShell in the extracted folder.
3. Create the first local administrator account:

   ```powershell
   .\Provision-First-User.ps1
   ```

   Enter the password and confirmation interactively. They are not command-line arguments or shell-history values. The first account receives the `senior_manager` role for local company ID `holding`. Use `-CompanyId` only when a different local company ID is intentionally required.
4. Start the application:

   ```powershell
   .\Start-HoldingSmart.ps1
   ```

   The launcher asks Windows to allocate an available localhost port and prints the exact Dashboard and API docs URLs in the PowerShell window. Open the printed Dashboard URL and sign in with the account just created. Keep the PowerShell window open while using the application. Press `Ctrl+C` in that window to stop it. Port allocation uses an OS-assigned listening socket, so an already-used port such as 8000 does not block startup.

## Local data and encryption keys

The launcher stores the SQLite database, document files and per-install secrets below:

```text
%LOCALAPPDATA%\HoldingSmart\
```

Back up this directory while the application is stopped. Keep both secret files with the data backup; losing the document key makes encrypted attachments unreadable. Do not copy secrets into Git, email or shared folders.

## Scope and limitations

- One local SQLite database; one-machine demonstration, evaluation and development only.
- Localhost binding only; the package is not exposed to the LAN and does not provide multi-user organizational hosting.
- It does not provision PostgreSQL 16, install a Windows service, configure TLS, or join organizational SSO/MFA.
- The portable archive does not bundle a ClamAV daemon, Tesseract, Poppler (`pdfinfo`/`pdftoppm`), Persian/English OCR traineddata, or the separate OCR worker. Do not interpret the portable build as providing production malware-scanning or OCR-engine coverage.
- OCR output requires the source deployment and separately configured OCR dependencies/worker; OCR output remains subject to human review.
- For multiple companies and concurrent organizational users, use the PostgreSQL 16 deployment described in the main README only after completing the production release gates.
- Do not use this SQLite package as a substitute for the PostgreSQL backup/restore and disaster-recovery plan.
- The CI smoke tests validate the tested local workflows; they do not certify absence of all defects, legal accuracy, security compliance, or production readiness.

## Candidate169 audit hardening and build identity

Candidate169 applies fail-closed audit handling across the malware-audit boundary, contract creation, draft metadata updates, submission for approval, staged approvals, status transitions and archiving. Contract-template/workflow operations and commercial mutation endpoints use the shared `write_audit_fail_closed` helper. If required audit persistence fails, the API returns a controlled HTTP 503 and the surrounding transaction rolls back the business write and idempotency reservation. Regression coverage exercises representative contract and supplier operations. No database schema or migration change was introduced by these audit-hardening changes.

- Candidate: `Candidate169`.
- Source branch: `feature/candidate-169-fail-closed-malware-audit-2026-12-30`.
- Build identity: use the exact GitHub Actions run and head commit shown in the run that produced this package. Do not copy a commit SHA, run number, or artifact ID from a prior package into this reusable guide.
- Artifact pairing: download the source bundle, source manifest, and Windows Portable ZIP from the same successful workflow run. Verify the source manifest and the Portable archive's `SHA256SUMS.txt` before use.
- The portable EXE remains the single-machine SQLite localhost build described above. It does not bundle ClamAV, Tesseract, Poppler or the separate OCR worker. `GO-LIVE` remains `NO-GO` pending independent security review, approved retention/quarantine policy, SSO/MFA, TLS/KMS/secrets, backup/restore/DR, load/soak, legal/commercial UAT and organizational sign-off.

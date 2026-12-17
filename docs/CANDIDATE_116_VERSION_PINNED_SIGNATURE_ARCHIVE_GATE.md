# Candidate 116 — version-pinned signature evidence and archive readiness

Date: 2026-12-17  
Project: Holding_Smart_Project_v0.9.1  
Base: Candidate 115 / 3f08e5b1c41abb70b6b085063e698c0065b2e36c  
Branch: feature/candidate-116-version-pinned-signature-archive-2026-12-17  
Head tested by CI run #1212: 84b5da1142730c5717222a2f1741788d8b7e7714  
Draft PR: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/129

## Finding

Creating a new contract version resets its lifecycle to draft, clears the approved version and increments the current version. Server-side gates already bind signature evidence and archival eligibility to the currently approved version. The dashboard, however, refreshed only the contract and version lists after version creation. Documents, signatures and archive readiness could remain displayed from the prior version until a later refresh. This was a stale-display/usability defect, not a demonstrated server-side archive bypass.

## Implementation

- Synchronize company and contract IDs across workflow, document and signature forms after version creation.
- Refresh the contract register, version history, document register, signature register and archive-readiness panel together.
- Add SQLite/API regression coverage for v1 approval, signed-copy evidence and independent review; v2 creation; stale evidence/review rejection; v2 re-approval and re-signing; and archive success only for v2.
- Add PostgreSQL 16 integration coverage for the same lifecycle, including a direct SQL assertion that the database archive constraint rejects the draft v2 state.
- Add a Node dashboard regression for form-context synchronization and refresh of all version-bound panels.

No schema migration or backend business-logic change is included. Existing server/database archive gates remain authoritative.

## Local verification

- Targeted contract/workflow/dashboard tests: 72 passed.
- python -m compileall -q app migrations tests: passed.
- node --check app/static/app.js and node --check app/static/contract_assignments.js: passed.
- PostgreSQL execution was unavailable locally because psycopg was not installed. Full test collection failed locally for the same dependency; a broader non-PostgreSQL run exceeded the local time limit and is not counted as passed.

## GitHub Actions — run #1212

Run: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/50057263503. All four jobs completed successfully on the Candidate 116 head:

- Linux/SQLite full suite: 270 passed, 55 skipped, 1 warning.
- Windows full suite: 270 passed, 55 skipped, 1 warning.
- PostgreSQL 16 integration: successful, including the new version-pinned signature/archive test and direct database archive-constraint assertion.
- Chromium browser E2E: 2 passed.
- Docker image builds and Docker Compose PostgreSQL runtime smoke: successful.
- Source manifest: 180 files verified. Source archive contained 193 ZIP entries; the extracted archive's manifest was re-verified.
- Windows launcher/API, self-contained portable build and smoke test outside the source checkout: successful.

## CI artifacts saved to Dropbox

All three files below were uploaded successfully and their Dropbox sizes were checked.

- Source bundle: /Holding_Smart_Project_v0.9.1/05_Final_Handover/HoldingSmart_Candidate116_CI1212_SourceBundle_2026-12-17.zip; 601,021 bytes; artifact SHA-256 550c3da584bcefc231ea6191ce18f710230cb0d778d57d8df1fcefd515d908ee.
- Source manifest: /Holding_Smart_Project_v0.9.1/05_Final_Handover/HoldingSmart_Candidate116_CI1212_SourceManifest_2026-12-17.zip; 9,206 bytes; artifact SHA-256 3aeffc78efb785f8ef5c92dd2a8d4456efe24f360ce765f5cfd22221e32e943b.
- Windows portable: /Holding_Smart_Project_v0.9.1/05_Final_Handover/HoldingSmart_Candidate116_CI1212_WindowsPortable_2026-12-17.zip; 44,493,115 bytes; artifact-container SHA-256 436824c9d6f2dff10f32eecd314c4353eaf33c9d97620e7a13905f8e1c01ca79; inner portable ZIP SHA-256 52d49e2e11455c7c260878b541f9081e4cdad08db95ab1779c637444c62bf90c.

## Remaining warnings and release gates

- Starlette/httpx deprecation warning remains in test execution.
- GitHub Actions reports Node.js 20 action deprecation; punycode and url.parse deprecation warnings also appear in runner tooling.
- PyInstaller reports hidden import psycopg_binary._uuid not found. This warning remains for packaging maintenance; the self-contained Windows build and external smoke test still succeeded.
- PR #129 remains Draft and unmerged. CI success is not code-review approval or production release authorization.
- Independent security assessment, organizational UAT, 500+ user / 20+ company load and soak testing, verified backup/restore/DR, monitoring and operational readiness remain mandatory before Go-Live.

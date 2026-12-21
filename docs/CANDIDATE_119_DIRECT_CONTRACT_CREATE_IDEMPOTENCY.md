# Candidate 119 — Direct contract creation idempotency

Date: 2026-12-22
Project: `Holding_Smart_Project_v0.9.1`
Parent baseline: Candidate 118, `110d568a0e4152ea8c2310f6d9302a0c655c32fd`
Candidate 119 head: `a618a9efd6f9b9d93a73e84fd67b648962f7e102`
CI: GitHub Actions run #1279, ID `50898939352`
PR: #134 (Draft, open, stacked on Candidate 118; not merged).

## Finding addressed

The direct create route `POST /api/contracts` created the contract root row, version 1 and `contract.created` audit event in one transaction, but had no explicit request idempotency key. A client retry after a network timeout could therefore encounter a duplicate contract-number conflict without safely retrieving the original creation response.

## Implemented behavior

- Optional `Idempotency-Key` header (16–128 allowed characters) added to direct contract creation.
- Tenant authorization is evaluated before a stored response can be replayed.
- `contracts.create` is claimed inside the same transaction as the contract row, initial version 1 and audit event.
- SQLite uses `BEGIN IMMEDIATE`; PostgreSQL relies on the existing unique idempotency reservation to serialize same-key concurrent requests.
- The first response is normalized through `ContractResponse` before storage, so a replay returns the same HTTP 201 and same response fields, including no DB-only columns.
- Same key with changed payload returns 409. A different key with a duplicate company contract number remains 409.
- No schema migration was added; the existing `api_idempotency_records`, contracts/version tables and audit ledger are reused.

## UI

The existing contract create form now generates a stable, payload-scoped key through the existing workflow idempotency helper. It sends the header with the POST request and clears the pending key only after the request succeeds; a failed/uncertain request retains the key for safe retry.

## Tests and exact CI evidence

Run #1279 on the exact Candidate 119 head passed all required jobs:
- `test`: 21/21 steps succeeded; pytest passed.
- `postgres-integration`: 15/15 steps succeeded.
- `browser-e2e`: 10/10 steps succeeded.
- `windows-smoke`: 15/15 steps succeeded.

New tests cover SQLite replay, changed-payload conflict, duplicate contract number, only one version and audit record, SQLite concurrent retry, RBAC/company isolation, UI key lifecycle, and PostgreSQL concurrent retries with one created contract/version/audit event.

## CI artifact integrity

Artifacts from the same run #1279:
- `holding-smart-source-bundle`, artifact 17481220881, downloaded as `HoldingSmart_Candidate119_Source_Bundle_CI1279.zip`; SHA-256 (downloaded outer artifact): `0133f64f7498a4c6749c339c557e736c0152f3fb6684c9b9014c1c2181ceb6c7`.
- `holding-smart-source-manifest`, artifact 17481056505, downloaded as `HoldingSmart_Candidate119_Source_Manifest_CI1279.zip`; SHA-256: `6e2eece3d0eb2fe202686e2a2cf25af07d3fdd8584e8c73ba91860b142922c29`.
- `holding-smart-windows-portable`, artifact 17480288333, downloaded as `HoldingSmart_Candidate119_Windows_Portable_CI1279.zip`; SHA-256: `d1d1c58a7d6738ace713815066944e19c6d348f1f0ef11225120e3a005e677d2`.

All three outer ZIP files pass CRC. The nested source ZIP passes CRC and contains 196 ZIP entries (184 extracted files, including the manifest). The manifest lists 183 source paths; all 183 SHA-256 entries match, with zero missing paths and zero mismatches. The only extra extracted file is the manifest itself. The nested Windows Portable ZIP passes CRC and contains 1,518 entries.

## Local test package — boundaries

The packaged `README_WINDOWS_PORTABLE.md` states this is a self-contained local Windows development/demo package:
- SQLite, loopback-only `127.0.0.1`.
- Run `Provision-First-User.ps1` once, then `Start-HoldingSmart.ps1`.
- Launcher asks the OS for an available port (port 0) and prints exact Dashboard/API-doc URLs.
- Local database, document files and secrets reside under `%LOCALAPPDATA%\HoldingSmart\`; the app must be stopped before backing up this folder, and both secret files must be retained with data.
- This does not provide PostgreSQL, LAN exposure, Windows service, TLS, organizational SSO/MFA or production operations.
- Do not use the local SQLite package for confidential live company data or as a substitute for PostgreSQL backup/DR testing.

## Remaining work / next module

- Reconcile the five auth/session write routes separately. Login/logout/change-password/revoke-session semantics are security-sensitive; do not blindly add generic idempotency to them.
- Verify full endpoint inventory, including document write-intent and workflow transition helper semantics, with source-linked tests rather than simple route counting.
- Continue the contract-template/metadata/approval/signature/archive journey UAT and then the commercial procurement/receipt/quality/return journey.
- Close required-field governance (DOC-001) only with approved per-template business/legal policy.
- Production remains NO-GO pending named organization owners/decision records, independent security assessment, SSO/MFA, immutable external audit, encrypted backup/restore/DR drills, 20+ company/500+ user load and soak, monitoring/runbooks, legal/privacy applicability and business UAT.

## Acceptance status

Candidate 119 source and four CI gates are green on its exact head. PR #134 remains Draft and unmerged; this is a testable candidate, not a production release or ISO/AFTA certificate.

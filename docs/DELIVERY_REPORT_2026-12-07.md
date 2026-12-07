# Holding Smart v0.9.1 — Final merge delivery report

Date: 2026-12-07

## Source of truth

- Repository: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- Main commit: `cf391a8a8d7ad1b2d4258d5ce41cfb478d77d5e2`
- PR #11: merged — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/11
- CI run on exact main merge commit: #47907034133 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47907034133

## What was merged

- PostgreSQL migration `012_audit_hash_chain.sql`.
- Per-company SHA-256 hash chain with event ID and UTC-normalized timestamp included in the digest.
- Rejection of unchained records written after the chain has started.
- Manager-authorized `GET /api/audit/integrity` endpoint with legacy/partial coverage reporting and external checkpoint validation.
- Keyset pagination capped at 256 events per query.
- Regression tests for timestamp and ID tampering, missing/unchained rows, middle/tail deletion, external checkpoint mismatch, and histories crossing the page boundary.

## Verification results

- All CI jobs passed on exact main commit `cf391a8`: Linux/SQLite/Docker, PostgreSQL 16 integration, and Windows smoke/portable build.
- Linux test suite: 52 passed, 5 skipped, 1 warning.
- Windows test suite: 52 passed, 5 skipped, 1 warning.
- Docker Compose startup and PostgreSQL runtime-role check passed; API runtime connected as `holding_app`.
- PostgreSQL 16 integration and encrypted backup/guarded restore job passed.
- Windows portable EXE launched on the CI runner and passed authenticated health, dashboard HTML, required API routes and isolated SQLite database checks.
- Source manifest: 66/66 files verified; Windows portable manifest: 969/969 files verified. Both ZIPs passed integrity tests. No missing files or hash mismatches.

## Download artifacts

GitHub Actions artifacts from run #47907034133:

| Artifact | ID | Expiry |
|---|---:|---|
| holding-smart-windows-portable | 16099510994 | 2027-01-06 |
| holding-smart-source-bundle | 16098844833 | 2027-01-06 |
| holding-smart-source-manifest | 16099580987 | 2027-01-06 |

SHA-256 of extracted release payloads:

- Windows portable ZIP: `9be9396a4e2d4c289743d081481a0c7114bd2ae209642974398f8d0e65584759`
- Source ZIP: `59efd35a25d8b2e304a0398d998be6287cc06d0c9ed5a980c6d932a55d7be6e8`

## How to run the Windows portable package

1. Extract the complete Windows ZIP to a local folder; do not run the EXE from inside the archive.
2. In PowerShell, run `.\Provision-First-User.ps1` and follow the interactive prompts to create the first local `senior_manager` account. The password is entered interactively and should not be passed as a command-line argument.
3. Run `.\Start-HoldingSmart.ps1`.
4. Open `http://127.0.0.1:8000/` and sign in. Stop the application with Ctrl+C in PowerShell.
5. Local database, documents and secrets are stored under `%LOCALAPPDATA%\\HoldingSmart\\`. Back up only while the application is stopped and protect the encryption keys separately.

## Release boundary — important

The Windows portable package uses SQLite and loopback access on one computer. It is a demo/development build, not a multi-user PostgreSQL deployment, Windows service installer or code-signed release. It is not approved for confidential live organizational data.

The PostgreSQL/Compose implementation is CI-tested but has not been deployed into the user's production infrastructure. The following gates remain open: GitHub branch protection and required checks, independent WORM/off-site audit retention and scheduled checkpoint export/replay, SSO/MFA and account recovery, production TLS/reverse proxy and secrets management, independent security review/penetration testing, scheduled encrypted off-site backups and DR drills, browser E2E, Windows service/MSI/code signing and 500+ user load testing. The warehouse module also remains a basic register/view rather than a complete inventory-control suite.

See `docs/SECURITY_AND_RELEASE_GATES.md` before a pilot or production deployment.

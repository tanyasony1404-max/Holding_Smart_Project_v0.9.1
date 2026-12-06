# Project checkpoint — 2026-12-06

## Source of truth and verified baseline

- Repository: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- Branch: `main`
- Verified source commit: `19f51886f67220625a69717acd33b2e9198ead55`
- CI run #161: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47697152653
- Overall CI conclusion: **success**
- Main test job: **22 passed, 2 skipped, 1 dependency deprecation warning**
- Separate PostgreSQL 16 integration job: **success**
- Compose runtime smoke: **success**; API connected as `holding_app`
- SHA-256 manifest: **47 files verified** and uploaded as CI artifact `holding-smart-source-manifest` (30-day artifact retention).

The main job ran Python compilation, JavaScript syntax validation, Docker image build, all SQLite/development tests, complete Docker Compose startup, runtime-role verification, manifest generation and strict manifest verification. The PostgreSQL job ran migrations and the contract/commercial integration tests with a non-superuser runtime role.

## Implemented capabilities

### Contracts
- Company-scoped contract register and unique contract number.
- Official/personal templates and contract creation from template.
- Version snapshots and history.
- Ordered legal → finance → executive approvals.
- Rejection requires a new version before resubmission.
- A new version invalidates the previous approval.
- Archive requires approval of the current version; archived contracts cannot receive new versions.
- Authenticated creator cannot approve their own version.
- Distinct authenticated accounts are required for each stage of the same version.

### Commercial affairs
- Suppliers and supplier invitations.
- RFQs, invited-supplier quotations and quotation comparison.
- Purchase order creation from a quotation and controlled issue.
- Partial/full receipt; cumulative receipt value cannot exceed PO value.
- Return per receipt; cumulative return value cannot exceed the value of that receipt.
- Purchase register with received, returned and outstanding amounts.

### Identity, authorization and audit
- PBKDF2-HMAC-SHA256 password hashes and random salts.
- Opaque bearer sessions, 12-hour expiry and revocable logout.
- Company memberships and the `user`, `specialist`, `manager`, `senior_manager` role ladder.
- Authenticated actor attribution for approvals and business mutations.
- Append-only business audit records and manager-only audit viewer/API.
- The application role cannot UPDATE/DELETE audit records.

### PostgreSQL and deployment
- SQLite fallback for direct Python/Windows development.
- PostgreSQL 16 Compose deployment with three separated roles: bootstrap administrator, migrator and runtime app.
- Ordered, immutable SQL migrations with checksum verification and advisory locking.
- HMAC-signed, short-lived, transaction-local tenant context.
- Forced PostgreSQL RLS on the main contract and commercial tables, including child/receipt/return/audit records.
- Runtime app is non-superuser, has no BYPASSRLS, does not own application tables and cannot create schema objects.
- Full Compose bootstrap/startup smoke tested in CI.
- Windows launcher, Dockerfile, Compose, interactive user provisioning, SQLite maintenance tools and SHA-256 manifest generator.

## Install/run pointers

Windows direct-run (SQLite development):

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\scripts\\run_windows.ps1
```

Docker Compose (PostgreSQL 16): copy `.env.example` to `.env`, replace all four credential/key placeholders with independent random secrets, then run:

```powershell
docker compose up --build -d
docker compose ps
```

Provision the first manager only after bootstrap and app startup:

```powershell
docker compose exec holding-smart python -m scripts.manage_users --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
```

Dashboard: http://127.0.0.1:8000/

Full setup and environment details are in `README.md`.

## Release integrity

Generate and verify a local source manifest:

```powershell
python -m scripts.release_manifest create
python -m scripts.release_manifest verify
```

The CI workflow creates and verifies `MANIFEST.sha256`, then uploads it as an artifact named `holding-smart-source-manifest`. The current verified run contains 47 checksummed files. The manifest excludes local secrets, private key material, databases, caches and virtual environments; `.env.example` is included.

## Remaining production gates

- Dedicated per-user RLS/least-privilege procedures for `auth_users`, `company_memberships` and `auth_sessions`; move account provisioning away from the public application role.
- Organization SSO, MFA, recovery, login rate limiting and administrator session revocation.
- Separate permission groups for legal, finance and executive approval according to organizational policy.
- Independent WORM audit storage, cryptographic hash-chain/signature and tested retention.
- Secure document/attachment storage, malware scanning, encryption and key lifecycle.
- Purchase order line items, quantities/units, warehouse receipt, inspection and quantity-based returns.
- Production PostgreSQL backup/restore drills, encrypted off-site retention, failover and connection pooling.
- Production TLS/reverse-proxy, secrets manager, monitoring, dependency scanning and penetration test.
- Browser E2E suite, Windows native installation/service test and load testing for the expected 500+ users.
- Independent threat modelling and security review of RLS, HMAC context, role grants and tenant-boundary operations.

**Release decision:** the repository is runnable and CI-validated in the tested CI environment; the product is **not yet approved for production or confidential live data**. CI success is not a security certification. Windows host installation and production recovery have not been independently tested.

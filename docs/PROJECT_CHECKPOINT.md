# Project checkpoint — 2026-12-06

## Source of truth and verified baseline

- Repository: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- Branch: `main`
- Verified feature baseline commit: `eade6f8fb210eaafbd8b3fa338ec5044176113eb`
- CI run #175: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47697805382
- CI result: **success**
- Main test job: **23 passed, 2 skipped, 1 dependency deprecation warning**
- Separate PostgreSQL 16 integration job: **success**
- Complete Docker Compose startup smoke: **success**
- Runtime API connection identity: `holding_app`
- SHA-256 manifest: **49 files verified** and uploaded as CI artifact `holding-smart-source-manifest` (30-day retention).

The main CI job ran Python compilation, JavaScript syntax validation, Docker image build, the SQLite/development test suite, the PostgreSQL 16 Compose startup/health smoke, application-role verification and release-manifest generation/verification. The PostgreSQL integration job provisioned separate roles, applied four ordered SQL migrations and ran contract/commercial integration tests under the runtime app role.

A later workflow-only cleanup change ensures Compose teardown also works when the smoke-test startup is skipped. That change is in the current branch and has its own CI run in progress/completion tracking.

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
- Purchase order creation from a quotation.
- Itemized purchase orders with item number, description, quantity to three decimal places, unit, unit price and rounded line amount.
- Order issue is blocked until at least one item exists and item totals exactly match the quotation amount.
- Database trigger and API both prevent adding items after order issue.
- Partial/full receipt; cumulative receipt value cannot exceed PO value.
- Return per receipt; cumulative return value cannot exceed the value of that receipt.
- Purchase register with received, returned and outstanding amounts.

**Remaining commercial limitation:** receipts and returns are still amount-based at the receipt level. Allocation of received/returned quantities to individual order items, inventory/warehouse stock movements and inspection workflow are not yet implemented.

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
- Four ordered SQL migrations with checksum verification and advisory locking.
- HMAC-signed, short-lived, transaction-local tenant context.
- Forced PostgreSQL RLS on the main contract and commercial tables, including purchase-order items and audit records.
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

CI creates and verifies `MANIFEST.sha256`, then uploads it as an artifact named `holding-smart-source-manifest`. Run #175 verified 49 files. Secret environment files, private key material, databases, caches and virtual environments are excluded; `.env.example` is included.

## Remaining production gates

- Dedicated per-user RLS/least-privilege procedures for `auth_users`, `company_memberships` and `auth_sessions`; move account provisioning away from the public application role.
- Organization SSO, MFA, recovery, login rate limiting and administrator session revocation.
- Separate permission groups for legal, finance and executive approval according to organizational policy.
- Independent WORM audit storage, cryptographic hash-chain/signature and tested retention.
- Secure document/attachment storage, malware scanning, encryption and key lifecycle.
- Quantity-based receipt/return allocation against each order item; warehouse/inventory records, inspection and stock movement controls.
- Production PostgreSQL backup/restore drills, encrypted off-site retention, failover and connection pooling.
- Production TLS/reverse-proxy, secrets manager, monitoring, dependency scanning and penetration test.
- Browser E2E suite, Windows native installation/service test and load testing for the expected 500+ users.
- Independent threat modelling and security review of RLS, HMAC context, role grants and tenant-boundary operations.

**Release decision:** the repository is runnable and CI-validated in the tested CI environment; the product is **not yet approved for production or confidential live data**. CI success is not a security certification. Windows host installation and production recovery have not been independently tested.

# Project checkpoint — 2026-12-07

## Source of truth and verified baseline

- Repository: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- Branch: `main`
- Current verified source commit: `ff2daaf962cc9fb03a69b167a02308e4c485bf77`
- GitHub Actions run #247: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47702496135
- Overall CI result: **success**
- Main test job: **25 passed, 2 skipped, 1 dependency deprecation warning**
- Separate PostgreSQL 16 integration job: **success**
- Python compilation, JavaScript syntax check and Docker image build: **success**
- Full PostgreSQL Compose startup and health smoke: **success**
- Runtime API connection identity: `holding_app`
- Source SHA-256 manifest: **47 files verified**
- Source ZIP: **57 entries**; after extraction the internal manifest verified all 47 source files
- Downloadable CI artifact: `holding-smart-source-bundle`, artifact ID `16008794439`, SHA-256 `6de307d7c030b416715b762f9c282950efe9e0bad6939aec2b633438ead382cc`, expires 2027-01-05.

The latest CI run validates the code, PostgreSQL integration and package handover at the commit above. The artifact includes the source checkout and `MANIFEST.sha256`; it is not a database backup or signed Windows installer.

## Implemented capabilities

### Contracts
- Company-scoped contract register and unique contract number.
- Official/personal templates and contract creation from template.
- Contract version creation from the dashboard, version history and creator attribution from the authenticated session.
- Ordered legal → finance → executive approvals.
- Rejection requires a new version before resubmission.
- A new version invalidates the previous approval and returns the contract to draft.
- Archive requires approval of the current version; archived contracts cannot receive new versions.
- Authenticated creator cannot approve their own version.
- Distinct authenticated accounts are required for each stage of the same version.

### Commercial affairs
- Suppliers and supplier invitations.
- RFQs with open/closed/awarded/cancelled lifecycle and a company-scoped RFQ register.
- Invited-supplier quotations and side-by-side comparison by supplier, amount, currency and delivery time.
- Manager-only one-time award of a submitted quotation; the winning RFQ status and draft purchase order are created atomically.
- A database unique index prevents one quotation from creating multiple purchase orders.
- Itemized purchase orders with item number, description, quantity to three decimal places, unit, unit price and rounded line amount.
- Order issue is blocked until at least one item exists and item totals exactly match the quotation amount.
- Partial/full receipt is allocated to order items; cumulative received quantity cannot exceed ordered quantity.
- Return is allocated to a specific receipt item; cumulative returned quantity cannot exceed that received quantity.
- Purchase register with received, returned and outstanding amounts.

### Dashboard and audit
- Persian RTL responsive dashboard with live counts for contracts, suppliers, open RFQs and in-progress purchase orders.
- Contract template/version/approval, supplier, RFQ/quotation comparison, purchase order, receipt/return and audit views.
- Login/logout for protected mode; manager-only audit viewer and API.
- Main contract and commercial mutations write audit events; runtime app role cannot update/delete audit rows.

### Identity, authorization and database
- PBKDF2-HMAC-SHA256 password hashes and random salts.
- Opaque bearer sessions, 12-hour expiry and revocable logout.
- Company memberships and the `user`, `specialist`, `manager`, `senior_manager` role ladder.
- PostgreSQL 16 with separate bootstrap administrator, migrator, auth-lookup, account-provisioner and runtime app roles.
- Seven ordered SQL migrations with checksum verification and advisory locking.
- HMAC-signed, short-lived, transaction-local tenant/user contexts and forced PostgreSQL RLS on the main business and identity/session tables.
- Runtime app is non-superuser, has no BYPASSRLS, does not own application tables and cannot create schema objects.
- Windows launcher, Dockerfile, Compose, interactive account-provisioning service, SQLite development maintenance tools and SHA-256 manifest generator.

## Install/run pointers

Windows direct-run (SQLite development):

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\scripts\\run_windows.ps1
```

Docker Compose (PostgreSQL 16): copy `.env.example` to `.env`, replace every credential and key placeholder with independent random values, then run:

```powershell
docker compose up --build -d
docker compose ps
```

Provision an account through the separate management profile:

```powershell
docker compose --profile management run --rm account-provisioner --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
```

Dashboard: http://127.0.0.1:8000/

Full setup, security settings and recovery limitations are described in `README.md`.

## Release integrity and package handover

CI #247 created and verified `MANIFEST.sha256`, generated the source ZIP, extracted it into a clean temporary directory and re-verified the manifest. The verified source bundle is uploaded as a GitHub Actions artifact:

- Run: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47702496135
- Artifact name: `holding-smart-source-bundle`
- Artifact ID: `16008794439`
- Artifact archive SHA-256: `6de307d7c030b416715b762f9c282950efe9e0bad6939aec2b633438ead382cc`
- Retention: 30 days, until 2027-01-05.

To create/verify a local manifest:

```powershell
python -m scripts.release_manifest create
python -m scripts.release_manifest verify
```

The manifest excludes secrets, private keys, local databases, caches, virtual environments and generated Python package metadata. It includes `.env.example`.

## Remaining production gates

- Independent security review and negative testing of the per-user RLS policies, SECURITY DEFINER search paths, HMAC context/key rotation and account-provisioning grants.
- Organization SSO, MFA, account recovery, login rate limiting and administrator session revocation.
- Separate permission groups for legal, finance and executive approval according to organizational policy.
- Independent WORM audit storage, cryptographic hash-chain/signature and tested retention.
- Secure document/attachment storage with malware scanning, encryption, key lifecycle and controlled downloads.
- Warehouse/inventory records, unit conversion rules, serial/batch traceability, goods inspection and stock movement controls.
- Production PostgreSQL backup/restore drills, encrypted off-site retention, failover, connection pooling and monitoring.
- Production TLS/reverse-proxy and secrets-manager setup, dependency scanning and penetration testing.
- Full browser E2E suite, Windows native service/installer test and load testing for the expected 500+ users.

**Release decision:** the software is runnable and CI-validated in the tested Linux/PostgreSQL environment, and a source handover bundle is available. It is **not yet approved for production or confidential live organizational data**. CI success is not a security certification; Windows host operation and production recovery are not independently validated.

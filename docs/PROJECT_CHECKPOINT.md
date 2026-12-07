# Project checkpoint — 2026-12-07

## Source of truth and verified baseline

- Repository: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- Branch: `main`
- Verified source and dashboard baseline: `0f054af63148de5fb9c106aa2bb3ab490d362e6c`
- GitHub Actions run #272: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47745041362
- Overall CI conclusion: **success**
- Main test suite: **28 passed, 2 skipped, 1 dependency deprecation warning**
- Separate PostgreSQL 16 integration job: **success**
- Python compilation, dashboard JavaScript syntax check and Docker image build: **success**
- Complete PostgreSQL Docker Compose startup/health smoke: **success**
- Runtime API database identity: `holding_app`
- Source SHA-256 manifest: **51 files verified**
- Source ZIP after clean extraction: **51 files verified against the included manifest**
- Source handover artifact: `holding-smart-source-bundle`, artifact ID `16028250217`, 101,596 bytes, expires **2027-01-06**
- Downloaded outer artifact SHA-256: `35bf89313a3194b4fbe99288b9ae1754c0ab4d8d29bb1fef315f2fb2bb5ca728`
- Inner source ZIP size: 106,501 bytes. The inner source ZIP comment identifies commit `0f054af63148de5fb9c106aa2bb3ab490d362e6c`.

The run validates the code and package at the commit above. The bundle contains source code and `MANIFEST.sha256`; it is not a database backup, signed installer or production deployment package.

## Implemented capabilities

### Contracts
- Company-scoped contract register and unique contract number.
- Official and personal templates; contract creation from a selected template.
- Dashboard contract-version creation, version history and authenticated creator attribution.
- Ordered legal → finance → executive approval stages.
- Rejection returns the contract to draft; resubmission requires a new version.
- A new version invalidates prior approval.
- Archive is permitted only after approval of the current version; archived contracts cannot receive a new version.
- The authenticated version creator cannot approve their own version.
- Each approval stage for a version requires a distinct authenticated account.

### Commercial affairs
- Supplier register and supplier invitations.
- RFQ lifecycle: open, closed, awarded and cancelled.
- Invited-supplier quotations and side-by-side comparison by amount, currency and delivery time.
- Manager-authorized one-time quotation award; RFQ award and draft purchase-order creation are atomic.
- A database uniqueness constraint prevents a quotation from creating multiple purchase orders.
- Itemized purchase orders with item number, description, quantity to three decimal places, unit, unit price and calculated line amount.
- A purchase order cannot be issued until it has items and the item total exactly balances the source quotation.
- Receipt allocation to purchase-order lines; cumulative received quantity cannot exceed ordered quantity.
- Return allocation to a receipt line; cumulative returned quantity cannot exceed the quantity received on that receipt line.
- Receipt register displays delivered quantity, returned quantity and remaining returnable quantity.
- Dashboard receipt and return forms now provide guided per-item quantity entry and calculate amounts automatically; manual JSON entry is not required.
- API and database triggers enforce line allocation and quantity/amount invariants.

### Dashboard, documents and audit
- Persian RTL responsive dashboard and role-gated views for contracts, templates, suppliers, RFQs/quotations, purchase orders, receipts/returns and audit.
- Live dashboard counts for contracts, suppliers, open RFQs and purchase orders in progress.
- Encrypted contract document storage with document SHA-256, list and authorized download endpoints.
- Authenticated business mutations create audit events; the runtime app role cannot update/delete audit rows.

### Identity, authorization and database
- PBKDF2-HMAC-SHA256 password hashing with per-user random salts.
- Opaque bearer sessions, 12-hour expiry and logout revocation.
- Company memberships and role ladder: `user`, `specialist`, `manager`, `senior_manager`.
- PostgreSQL 16 with distinct bootstrap administrator, migration owner, auth lookup, account provisioner and runtime application roles.
- Eight ordered SQL migrations, checksum verification and advisory locking.
- HMAC-signed short-lived tenant and user contexts, with forced PostgreSQL RLS over the principal business and identity/session tables.
- Runtime `holding_app` role is not a superuser, does not have BYPASSRLS, does not own application tables and cannot create schema objects.
- Windows launcher, Dockerfile, Compose setup, separate account-provisioning profile, SQLite development maintenance and source-manifest utilities.

## Installation and startup pointers

Windows direct-run (SQLite development only):

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\scripts\\run_windows.ps1
```

PostgreSQL 16 Docker Compose:

1. Copy `.env.example` to `.env`.
2. Replace every credential/key placeholder with independent random values. Use at least 24 characters for database passwords and at least 64 characters for `HOLDING_RLS_SECRET`.
3. Run:

```powershell
docker compose up --build -d
docker compose ps
```

Provision an account through the separate management profile:

```powershell
docker compose --profile management run --rm account-provisioner --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
```

Dashboard: http://127.0.0.1:8000/

Full instructions are in `README.md`. Do not use default/example credentials.

## Source bundle and integrity

The GitHub Actions run #272:
- created and verified `MANIFEST.sha256` for 51 source files;
- built the nested source ZIP;
- extracted it to a clean temporary folder and verified all 51 included files against that manifest;
- uploaded the handover package under `holding-smart-source-bundle`.

Artifact link: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47745041362

A separately downloaded copy of that artifact was verified in the working environment. The outer download was 101,596 bytes with SHA-256 `35bf89313a3194b4fbe99288b9ae1754c0ab4d8d29bb1fef315f2fb2bb5ca728`; its inner source ZIP was 106,501 bytes and its manifest verified 51 files.

Local commands:

```powershell
python -m scripts.release_manifest create
python -m scripts.release_manifest verify
```

The manifest omits secrets, private key material, database files, caches and virtual environments; it includes the non-secret `.env.example`.

## Remaining production release gates

- Independent security review and negative testing of RLS, SECURITY DEFINER functions, tenant/user HMAC contexts, role grants and account-provisioning workflow.
- Organization SSO, MFA, account recovery, login throttling and administrative session revocation.
- Separate legal/finance/executive permission groups and delegation policy according to organizational rules.
- Independent WORM audit retention, signed hash-chain verification and retention jobs.
- Secure attachments with malware scanning, encryption, key rotation and controlled downloads; the current document path still needs independent operational review.
- Warehouse/inventory records, unit conversion, serial/batch traceability, goods inspection and stock movement.
- Production PostgreSQL backup/restore drills, encrypted off-site retention, failover, connection pooling and monitoring.
- Production TLS/reverse-proxy and secrets-manager setup, dependency scanning and penetration testing.
- Full browser E2E coverage, native Windows service/installer testing and load testing for the expected 500+ users.

**Release decision:** the source is runnable and CI-validated in the tested Linux/PostgreSQL environment. It is **not approved for production or confidential live organizational data**. CI success is not a security certification; Windows host operation and disaster recovery have not been independently validated.

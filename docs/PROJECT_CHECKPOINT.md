# Project checkpoint — 2026-12-07

## Source of truth and verified baseline

- Repository: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- Branch: `main`
- Source baseline verified on `main`: `794279216e1e0e99d826278cc50664dfdfe52415`
- Encrypted PostgreSQL backup/restore feature merged in commit: `9426c344943bc553fec09710d55e36cffe7d9618`
- GitHub Actions run #335: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47837621367
- Overall CI conclusion: **success**
- Main Linux test suite: **40 passed, 5 skipped, 1 dependency deprecation warning**
- Windows SQLite test suite: **40 passed, 5 skipped, 1 dependency deprecation warning**
- Separate PostgreSQL 16 integration job: **5 passed**
- Python compilation, dashboard JavaScript syntax and Docker image build: **success**
- Full PostgreSQL Docker Compose startup/health smoke: **success**
- PostgreSQL maintenance image build, management-profile config and maintenance CLI smoke: **success**
- Encrypted PostgreSQL custom-format backup and restore to an isolated test database, including safety backup, owner/ACL, SECURITY DEFINER ownership and forced-RLS verification: **success**
- Runtime API database identity: `holding_app`
- Windows PowerShell launcher, SQLite initialization, authenticated health endpoint, dashboard HTML and OpenAPI authentication/contract routes: **success**
- Source SHA-256 manifest: **58 files verified**
- Source ZIP after clean extraction: **58 files verified against the included manifest**
- Source bundle artifact ID `16068057570` and manifest artifact ID `16068550911`; both expire 2027-01-06.

CI run #335 validates the current `main` tree, including the updated handover and release documents, plus Windows direct execution, SQLite connection/file lifecycle, account-enumeration protections, login throttling, authenticated session revocation, encrypted PostgreSQL backup/restore and the existing contract, commercial, warehouse and inventory baseline. The source archive contains source code and `MANIFEST.sha256`; it is not a database backup, signed installer or production deployment package.

## Implemented capabilities

### Contracts
- Company-scoped contract register and unique contract number.
- Official/personal templates and contract creation from a selected template.
- Dashboard contract-version creation, version history and authenticated creator attribution.
- Ordered legal → finance → executive approval.
- Rejection returns the contract to draft; resubmission requires a new version.
- A new version invalidates prior approval.
- Archive is allowed only after approval of the current version; archived contracts cannot receive new versions.
- The authenticated version creator cannot approve their own version.
- Every approval stage for a version requires a distinct authenticated account.

### Commercial affairs
- Supplier register and supplier invitations.
- RFQ lifecycle: open, closed, awarded and cancelled.
- Invited-supplier quotations and side-by-side comparison by amount, currency and delivery time.
- Manager-authorized one-time quotation award; RFQ status change and draft PO creation are atomic.
- Database uniqueness prevents a quotation from generating multiple purchase orders.
- Itemized purchase orders with item number, description, quantity to three decimal places, unit, unit price and calculated line amount.
- Order issue is blocked until there are items and their total exactly matches the quotation amount.
- Receipt allocation to order items; cumulative received quantity cannot exceed ordered quantity.
- Return allocation to a receipt item; cumulative returned quantity cannot exceed quantity received on that receipt line.
- Receipt register displays delivered, returned and remaining returnable quantity by line.
- Guided dashboard receipt/return allocation forms calculate the amount from each entered line quantity; manual JSON entry is not required.
- API and database triggers enforce allocation quantity and monetary invariants.

### Warehouse and inventory
- Company-scoped warehouse register with unique codes and one default warehouse per company; the first warehouse is automatically the default unless an explicit default is selected later.
- New receipt requires an active destination warehouse belonging to the same company as the purchase order.
- Warehouse-specific on-hand stock is derived per purchase-order line from receipt item allocations less supplier-return allocations; historical receipts remain unassigned and are excluded from this new warehouse-based view.
- Persian RTL dashboard includes warehouse register and current inventory view; receipt entry loads the company's warehouse list.

### Dashboard, documents and audit
- Persian RTL responsive dashboard and role-gated views for contracts, templates, suppliers, RFQs/quotations, POs, receipts/returns and audit.
- Live dashboard counts for contracts, suppliers, open RFQs and POs in progress.
- Encrypted contract document storage with SHA-256, list and authorized download endpoints.
- Contract/commercial mutations write audit events; runtime app role cannot update/delete audit rows.

### Identity, authorization and database
- PBKDF2-HMAC-SHA256 password hashes and per-user random salts.
- Opaque bearer sessions, 12-hour expiry, single-session logout and authenticated account-wide logout across all company memberships.
- PostgreSQL maintenance tooling: custom-format `pg_dump` archives encrypted with streaming AES-256-GCM; restore validates archive integrity, requires explicit overwrite confirmation and first creates a separate encrypted pre-restore safety backup.
- Backup encryption key is independent from RLS and document keys; encrypted contract attachments are stored in a separate volume and require their own backup/key protection.
- Account-wide logout uses a PostgreSQL SECURITY DEFINER function bound to the signed current-user context; the API cannot revoke another user’s sessions and has no direct UPDATE privilege on `auth_sessions`.
- Persistent login throttling: 5 failures per normalized account or 20 failures per client IP in a 15-minute window, with a 15-minute lockout. Account lockout returns the same generic HTTP 401 as invalid credentials; only the IP-wide limit returns HTTP 429 with `Retry-After`.
- Unknown-account logins perform a dummy PBKDF2 verification using the same work factor, reducing timing-based account enumeration. Tests compare the generic response for registered and unregistered emails.
- Throttle identifiers are domain-separated HMAC-SHA256 values; raw email addresses and IP addresses are not stored. A successful login clears only the account counter, not the shared IP counter.
- Company memberships and role ladder: `user`, `specialist`, `manager`, `senior_manager`.
- PostgreSQL 16 with distinct bootstrap administrator, migrator, auth lookup, account provisioner and runtime app roles.
- Eleven ordered SQL migrations (001–011) with checksum verification and advisory locking; 009 adds warehouse inventory, 010 adds login throttling and 011 adds signed-context-bound account-owned session revocation.
- HMAC-signed short-lived tenant/user contexts and forced PostgreSQL RLS on principal business and identity/session tables.
- Runtime `holding_app` is not superuser, has no BYPASSRLS, does not own application tables and cannot create schema objects.
- Windows PowerShell launcher, direct Windows SQLite startup smoke, Dockerfile/Compose, separate account-provisioning profile, SQLite development maintenance and SHA-256 manifest utilities.
- SQLite connections commit/rollback and close on context exit; SQLite backup/restore closes database handles before atomic file replacement, avoiding Windows file-lock errors.

## Installation pointers

Windows direct-run (SQLite development only):

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\scripts\\run_windows.ps1
```

PostgreSQL 16 Docker Compose:

1. Copy `.env.example` to `.env`.
2. Replace every placeholder with independent random values. Database passwords should be at least 24 characters and `HOLDING_RLS_SECRET` at least 64 characters.
3. Run:

```powershell
docker compose up --build -d
docker compose ps
```

Provision a manager using the separate management profile:

```powershell
docker compose --profile management run --rm account-provisioner --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
```

Dashboard: http://127.0.0.1:8000/

Full setup is documented in `README.md`.

## Source integrity

CI run #335 generated and verified `MANIFEST.sha256` (58 source files), created the source ZIP, extracted it into a clean temporary directory and re-verified all 58 files. The manifest and bundle artifacts are uploaded in the run above.

Local commands:

```powershell
python -m scripts.release_manifest create
python -m scripts.release_manifest verify
```

The manifest excludes secrets, private keys, database files, caches and virtual environments; it includes the non-secret `.env.example`.

## Remaining production release gates

- Independent security review and negative testing of RLS, SECURITY DEFINER functions, tenant/user HMAC contexts, grants and account provisioning.
- Organization SSO/MFA, account recovery and administrator session revocation.
- Independent security review of rate-limit policy, trusted reverse-proxy identity handling and operational lockout recovery.
- Separate legal/finance/executive permission groups and delegation policies matching the organization.
- Independent WORM audit retention, signed hash-chain verification and retention jobs.
- Secure attachment workflow with malware scanning, encryption, key rotation and controlled downloads.
- Standard product/SKU catalog, unit conversion, serial/batch traceability, goods inspection, stock issue/transfer/adjustment, stocktaking and inventory valuation.
- Automated backup scheduling, encrypted off-site retention, recurring restore drills, failover, connection pooling and monitoring. Encrypted manual PostgreSQL backup/restore is implemented and CI-tested, but organizational retention/DR operations are not yet scheduled.
- Production TLS/reverse proxy and secrets manager, dependency scanning and penetration testing.
- Browser E2E, native Windows service/installer testing and load testing for the expected 500+ users.

**Release decision:** source code is runnable and CI-validated in Linux/SQLite, Windows/SQLite and PostgreSQL 16 Docker environments. It is **not approved for production or confidential live organizational data**. CI success is not security certification; native Windows installer/service deployment, production TLS, backup/restore drills, failover and disaster recovery are not yet independently validated.

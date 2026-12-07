# Project checkpoint — 2026-12-07

## Source of truth and verified baseline

- Repository: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- Branch: `main`
- Source baseline on `main`: `659f2020ce99bdb5f35183daeec6c3b1599439dc`
- Windows portable application package originally merged in commit: `4b59f4ac1cde3726119190e204605ea309424624`
- PR #7 (first-run authenticated company context) merged to `main` on 2026-12-07: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/7
- PR #8 (Windows portable AES document-key decoding) merged to `main` on 2026-12-07: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/8
- PR #9 (dashboard navigation and contract attachment UI) merged to `main` on 2026-12-07: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/9
- PR #10 (browser security headers, API no-store controls and production API-docs gating) merged to `main` on 2026-12-07: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/10
- Last successful GitHub Actions run #364 (on pre-PR-10 commit `3227bce047e844005c58bd09dd8bdcaf3bcefc39`): https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47898662018
- Verified current main commit: `659f2020ce99bdb5f35183daeec6c3b1599439dc`
- Last pre-PR-10 CI conclusion: **success**; no GitHub Actions run is currently recorded for PR #10 or merge commit `659f2020ce99bdb5f35183daeec6c3b1599439dc`.
- Main Linux test suite: **44 passed, 5 skipped, 1 dependency deprecation warning**
- Windows SQLite test suite: **44 passed, 5 skipped, 1 dependency deprecation warning**
- Separate PostgreSQL 16 integration job: **5 passed**
- Python compilation, dashboard JavaScript syntax and application/maintenance Docker image builds: **success**
- Full PostgreSQL Docker Compose startup/health smoke: **success**
- Encrypted PostgreSQL custom-format backup/restore to an isolated PostgreSQL 16 database, including a safety backup and owner/ACL/SECURITY DEFINER/forced-RLS verification: **success**
- Windows PowerShell source launcher, SQLite initialization, authenticated health endpoint, dashboard HTML and auth/contract OpenAPI routes: **success**
- First local `senior_manager` provisioning, company membership creation, password hash verification and password-output suppression: **success**
- Windows self-contained PyInstaller package build, execution outside the source checkout, authenticated health, SQLite creation, dashboard and API smoke: **success**
- Windows portable distribution ZIP and internal SHA-256 file manifest: **success**
- Runtime PostgreSQL API database identity: `holding_app`
- Source SHA-256 manifest: **63 files verified**
- Clean-extracted source ZIP: **63 files verified against the included manifest**
- Source bundle artifact ID `16094489227` (135,909-byte GitHub artifact; extracted source ZIP 142,750 bytes); manifest artifact ID `16095177438` (3,248-byte artifact); Windows portable package artifact ID `16096040644` (27,208,410-byte GitHub artifact; extracted package ZIP 27,400,033 bytes). All expire 2027-01-06.
- Extracted portable ZIP SHA-256: `2c8f072460e1405d734e286a02dc4f3a74fbcad28773f70f569eaf5c642adc3c`.
- Extracted source ZIP SHA-256: `56e6379ab288283be4eef3995d84ac71a5953324809be959458c481bea18fac7`.

CI run #364 validates the preceding `main` tree at `3227bce047e844005c58bd09dd8bdcaf3bcefc39` across Linux/SQLite, Windows/SQLite and PostgreSQL 16, including automated first-manager provisioning, authenticated dashboard company selection, strict decoding of padded and unpadded AES document keys, safe dashboard view switching, and the self-contained Windows portable package. The package is a local single-machine SQLite demo/development build, not a production installer or multi-user PostgreSQL deployment. The source ZIP is source code and `MANIFEST.sha256`, not a database backup.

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
- Authenticated company selector is populated from the signed-in user’s actual company memberships; the highest assigned role per company is displayed.
- Switching companies synchronizes every company-scoped form, order register and audit filter; dashboard metrics query the active company rather than a hard-coded demo identifier.
- With authentication required, operational navigation/views stay hidden until login and are cleared again on logout.
- Live dashboard counts for contracts, suppliers, open RFQs and POs in progress.
- Encrypted contract document storage with SHA-256, list and authorized download endpoints.
- AES-256 document-key parsing strictly validates base64url and accepts both padded environment keys and legacy unpadded 32-byte keys generated by earlier Windows portable installers; new Windows installs retain canonical base64 padding.
- Contract attachment controls are wired in the Persian dashboard: multipart upload uses the browser-generated boundary, the attachment register shows version/type/size/SHA-256, and downloads use the authenticated session.
- Dashboard navigation uses explicit DOM collection iteration; a Node DOM harness verifies that multiple views and navigation items switch correctly. This is a focused behavior test, not a full browser end-to-end suite.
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
- Windows PowerShell source launcher and a self-contained portable Windows EXE package (with interactive first-manager provisioning and per-user LOCALAPPDATA data/key storage); the packaged EXE is smoke-tested independently of the source checkout and binds only to localhost.
- Dockerfile/Compose, separate PostgreSQL account-provisioning profile, SQLite development maintenance, encrypted PostgreSQL backup/restore and SHA-256 manifest utilities.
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

CI run #364 generated and verified `MANIFEST.sha256` (63 source files), created the source ZIP, extracted it into a clean temporary directory and re-verified all 63 files. The Windows portable ZIP was independently checked: 969 package file hashes matched `SHA256SUMS.txt` with zero missing files or mismatches. The source bundle and manifest are uploaded as GitHub Actions artifacts. The separate Windows portable package includes `SHA256SUMS.txt` for package file verification.

Local commands:

```powershell
python -m scripts.release_manifest create
python -m scripts.release_manifest verify
```

The manifest excludes secrets, private keys, database files, caches and virtual environments; it includes the non-secret `.env.example`.

## Follow-up after PR #10 — 2026-12-07

- Merged commit: `659f2020ce99bdb5f35183daeec6c3b1599439dc` (PR #10).
- Application responses now include a restrictive dashboard Content-Security-Policy, `nosniff`, clickjacking protection, Referrer-Policy, Permissions-Policy, COOP and CORP. HSTS is sent only for HTTPS requests.
- Company/business API responses use `Cache-Control: no-store`, `Pragma: no-cache` and `Expires: 0`.
- Interactive Swagger/ReDoc consoles are disabled when authentication is required; the machine-readable `/openapi.json` endpoint remains available for health/deployment smoke checks.
- Current `app/main.py` and `tests/test_security_headers.py` were compared against GitHub blob hashes and match the checked-out test copy exactly.
- Local validation on that exact source content: Python compilation passed, `node --check app/static/app.js` passed, and SQLite/development pytest suite completed with **47 passed**. The PostgreSQL integration test module was excluded from this local run because `psycopg` is not installed in the local execution environment.
- There is no new remote CI result for PR #10/current main. CI #364 is successful but ran before PR #10; do not treat its Windows, PostgreSQL, or portable-package checks as validation of commit `659f202`.
- Windows portable and source artifacts from CI #364 predate PR #10 and must be rebuilt from the updated main tree before distributing them as this security-hardening release.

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
- Browser E2E, native Windows service/installer/code-signing, production TLS/reverse proxy and load testing for the expected 500+ users. The portable Windows EXE is validated for local demo/development only.

**Release decision:** source and a self-contained Windows local demo package are runnable and CI-validated; PostgreSQL 16 Docker runtime and encrypted manual backup/restore are also CI-tested. The product is **not approved for production or confidential live organizational data**. Native Windows service/installer deployment, production TLS, SSO/MFA, independent security review, scheduled/off-site backup, DR drills, browser E2E and 500+ user load testing remain release gates.


## Continuation checkpoint — 2026-12-07 19:51 UTC

This section supersedes the older baseline summary above where commit and CI numbers differ.

- Current `main` HEAD: `f3038a6d549a887672bf13f31f3bfeaae8a81e77`.
- PR #10 (security response headers and sensitive API cache controls) is merged to `main`.
- CI run #365 for PR #10 completed successfully: Linux 47 passed / 5 skipped; Windows 47 passed / 5 skipped; PostgreSQL 16 integration passed (5 tests); Windows launcher, portable EXE smoke, Compose, source packaging and manifests passed. See https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47902744352.
- CI run #367 for the current main documentation commit completed successfully: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47903481037.
- CI run #368 completed successfully for main commit `c69c0449b4593d1ecab7a9e7fb8a4fa62fc076cf`: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47903489802.
- Latest main CI #365 artifacts were downloaded and verified: source archive and Windows portable ZIP integrity passed; all 63 source-manifest files and all 969 Windows portable-file SHA-256 entries matched. These artifacts do not contain PR #11.
- PR #11 is open and not merged: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/11.
- PR #11 adds migration `012_audit_hash_chain.sql`, per-company SHA-256 chained audit events (including UTC-normalized timestamps), a manager-only `GET /api/audit/integrity` endpoint, explicit legacy/partial coverage reporting, and detection of modified rows, removed middle rows, and unchained insertions after chain start.
- Local non-PostgreSQL validation on the PR #11 working snapshot: 46 passed; Python compilation and dashboard JavaScript syntax checks passed. PostgreSQL was not available in that local environment.
- First PR #11 PostgreSQL CI run #369 exposed one stale restore-test expectation (11 migrations rather than 12). The latest branch commit `b37a681689eef9e4261a767ed5ed522a2d4a23b7` updates the encrypted-restore assertion to require 12 migrations and explicitly checks that `012_audit_hash_chain.sql` is restored.
- A queued run #370 references an earlier branch commit; its result is not evidence for the latest PR head. CI must be rerun against the latest PR head before merge.
- Independent WORM/off-site audit retention and external chain-head anchoring remain mandatory. The in-database chain cannot detect deletion of the last event or a privileged administrator rewriting all records and recomputing the chain.


## Audit chain continuation — security review follow-up

- PR #11 now hashes the immutable database row ID and the UTC-normalized event timestamp; the PostgreSQL identity sequence is reserved before INSERT and SQLite reserves a writer lock before reading `sqlite_sequence`.
- The integrity verifier uses keyset pagination with a hard 256-row batch limit; it does not fetch the entire audit history into memory.
- Integrity verification supports an externally retained checkpoint pair `(chain_head_event_id, chain_head)`. The API exposes a candidate checkpoint and accepts the pair as query parameters to validate it. Strict `valid=true` requires a matching external checkpoint and fully chained history.
- Regression tests added for event ID rewriting, deletion of the anchored tail event, and a 260-event history crossing the 256-row page boundary.
- This API is a verification surface, not an external retention system. Scheduled export to independently controlled WORM/off-site storage and recovery/replay of checkpoints remain release gates.


## Final continuation checkpoint — 2026-12-07 20:06 UTC

This section supersedes earlier PR #11 and CI-pending statements in the historical continuation notes above.

- Current `main` HEAD: `cf391a8a8d7ad1b2d4258d5ce41cfb478d77d5e2` (merge commit for PR #11).
- PR #11 is merged and closed: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/11.
- Merge commit adds `012_audit_hash_chain.sql`, the per-company SHA-256 audit chain, UTC timestamp and immutable row-ID coverage, unchained-event rejection, bounded 256-row keyset verification, external checkpoint validation and regression coverage. All five PR review threads were resolved before merge.
- CI run #47907034133 on the exact merge commit completed successfully across all three jobs: Linux/SQLite/Docker, PostgreSQL 16 integration and Windows smoke/portable packaging. Run: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47907034133.
- Linux suite: 52 passed, 5 skipped, 1 warning. Windows suite: 52 passed, 5 skipped, 1 warning. Docker Compose runtime smoke confirmed the API connects using the restricted `holding_app` database role. PostgreSQL 16 integration and encrypted backup/restore job passed.
- Windows portable application launched on the Windows runner and passed authenticated health, dashboard HTML, required API routes and isolated SQLite database checks. The final package contains 974 ZIP entries; all 969 internal SHA-256 entries verify.
- Source archive manifest: 66 files verified with zero missing files and zero hash mismatches. Windows portable manifest: 969 files verified with zero missing files and zero hash mismatches.
- Final Windows portable inner ZIP SHA-256: `9be9396a4e2d4c289743d081481a0c7114bd2ae209642974398f8d0e65584759`. Final source inner ZIP SHA-256: `59efd35a25d8b2e304a0398d998be6287cc06d0c9ed5a980c6d932a55d7be6e8`.
- GitHub Actions artifacts from run #47907034133: Windows portable artifact ID `16099510994`, source bundle ID `16098844833`, source manifest ID `16099580987`; expiry 2027-01-06.

## Remaining production gates — do not mark as complete

- The Windows portable package is a single-machine SQLite demo/development build bound to loopback. It is not a multi-user PostgreSQL deployment, Windows service installer, code-signed release or approved processor of confidential live data.
- The repository `main` branch is still unprotected: required status checks are disabled. The GitHub API integration used in this run exposes read-only branch-protection inspection, not branch-protection mutation. Browser-based GitHub access must be connected before enabling rules that require PR review and the Linux, PostgreSQL and Windows checks.
- External WORM/off-site audit retention and a scheduled process to export, retain and replay independent chain-head checkpoints are not yet provisioned. The database-only chain cannot prove that its final event was not deleted or that a privileged administrator did not rewrite the entire database and recompute hashes.
- A production PostgreSQL environment has not been deployed into the user's infrastructure. CI validates PostgreSQL 16 and Compose, not the user's production host/network/secrets.
- Remaining operational release gates include TLS/reverse proxy and secrets management, SSO/MFA and account recovery, independent security review and penetration testing, scheduled encrypted off-site backup plus recovery drills, browser E2E, Windows service/MSI/code signing, and realistic load testing for the expected 500+ users.
- The current basic warehouse view is not a complete inventory-management system; SKU normalization, unit conversion, serial/batch traceability, inspection, stock issue/transfer/adjustment, stocktaking and valuation remain incomplete.

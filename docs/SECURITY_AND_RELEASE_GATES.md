# Security and release gates

## Current status

This is a development and pre-pilot codebase. It is **not approved for production or confidential organizational data**. The Windows direct-run path uses SQLite unless `DATABASE_URL` is set. Docker Compose uses PostgreSQL 16, separate bootstrap/migrator/auth-lookup/provisioner/app roles, and authentication by default.

GitHub Actions run #347 validates the merged `main` tree, including first-manager provisioning for the self-contained Windows portable EXE, direct Windows launcher and SQLite file-handle lifecycle, account-enumeration protections, login throttling, authenticated account-wide session revocation, encrypted PostgreSQL backup/restore and the contract/commercial/warehouse baseline. It includes Linux and Windows suites, PostgreSQL 16 integration, full Compose startup, maintenance image build, portable EXE startup outside the source checkout, source-manifest verification and source handover packaging. CI success is not a security certification or production-readiness decision.

## Implemented security baseline

- Passwords are hashed with PBKDF2-HMAC-SHA256 and per-password random salts.
- Login issues a high-entropy opaque bearer token; only its SHA-256 digest is stored server-side.
- Sessions expire after 12 hours and can be revoked by logout.
- An authenticated user can revoke all active sessions belonging to their own account across all company memberships using `POST /api/auth/logout-all`; the dashboard requires explicit confirmation. Other users’ sessions are unaffected.
- PostgreSQL implements this through a `SECURITY DEFINER` function that validates the signed user context against the target account ID. The runtime application role receives EXECUTE only and no direct UPDATE permission on `auth_sessions`.
- PostgreSQL maintenance tooling creates custom-format `pg_dump` archives encrypted with streaming AES-256-GCM and an independent 32-byte key. Restore verifies decryption/archive integrity, requires explicit overwrite confirmation and creates a separate encrypted backup of the current target before applying changes in one PostgreSQL transaction.
- Backup file permissions are platform-specific: POSIX backup files are mode `0600`; Windows relies on the destination folder’s NTFS ACL and requires restricted access. The database archive does not include the separate encrypted contract-document volume or external key material.
- Persistent failed-login throttling counts attempts by normalized email and client IP: 5 account failures or 20 IP failures in a 15-minute window trigger a 15-minute lockout.
- Account-specific lockout is intentionally indistinguishable from invalid credentials: both return the same generic HTTP 401 response without `Retry-After`. Only the shared IP-wide limit returns HTTP 429 with `Retry-After`.
- Unknown/inactive accounts still execute dummy PBKDF2-HMAC-SHA256 verification with the same work factor as a stored password hash to reduce timing-based account enumeration.
- Only domain-separated HMAC-SHA256 identifiers are stored for throttle buckets, derived from `HOLDING_RLS_SECRET`; raw email addresses and IP addresses are not persisted. Successful login clears the account counter only and leaves the shared IP bucket intact.
- Company memberships and role thresholds are checked server-side for contract, template, supplier, RFQ, quotation, purchase-order, receipt, return, warehouse and inventory endpoints.
- Roles currently available: `user`, `specialist`, `manager`, `senior_manager`.
- Authenticated creator and approver attribution is derived from the server-validated session.
- An authenticated version creator cannot approve that same version.
- An authenticated user cannot approve more than one stage of the same contract version; subsequent stages require distinct accounts.
- Approval stage order and version binding are enforced; archive requires approval of the current version.
- Main contract and commercial mutations write audit events. SQLite and PostgreSQL block ordinary audit event UPDATE/DELETE; the app role lacks UPDATE/DELETE rights on audit events.
- PostgreSQL SQL migrations are ordered, protected with an advisory lock and checksum-verified.
- PostgreSQL Compose uses distinct database administrator, migration-owner, auth-lookup (NOLOGIN), account-provisioner and runtime application roles. The runtime app role is a non-superuser, has no BYPASSRLS, does not own application tables and has no schema CREATE privilege. Account creation is isolated in the temporary `account-provisioner` service.
- PostgreSQL RLS is enabled and forced on the main business and identity tables: contracts, templates, contract versions/approvals, suppliers, RFQs/invitations/quotations, purchase orders, purchase-order items, receipt headers and item allocations, return headers and item allocations, audit events, users, company memberships, sessions and warehouses.
- Business RLS policies require a signed, transaction-local company/user context. Identity/session RLS requires a separately signed user-only context. Private SECURITY DEFINER functions verify short-lived proofs; the HMAC key is held in a private database schema inaccessible to the runtime app role.
- PostgreSQL row locks serialize contract approval, purchase-order issue, item registration, delivery allocation and return allocation.
- Receipt allocations are bound to order items and receipts; total received quantity cannot exceed ordered quantity. Return allocations are bound to a receipt item and the same receipt; returned quantity cannot exceed quantity received on that receipt line.
- API validation and database triggers verify allocation amount against fixed-point quantity and ordered unit price.
- Purchase orders require at least one item and exact equality between line-item total and the source quotation amount before issue.
- RFQs have a bounded lifecycle (open, closed, awarded, cancelled). A manager can award one submitted quotation and the RFQ status update plus PO creation share a transaction. A database unique index prevents reuse of one quotation for multiple POs.
- Dashboard receipt/return allocation forms allow quantity entry per available line, calculate monetary values automatically, and display the remaining quantity available for return.
- Company-scoped warehouse directory enforces unique codes and one default warehouse per company. New receipts must select an active warehouse from the same company; a PostgreSQL trigger also checks this association. A basic warehouse stock view derives quantity per purchase-order line from receipt allocations minus supplier returns; historical receipts without a warehouse remain unassigned and are not included.

## Latest database and release verification

GitHub Actions run #347 completed successfully:
https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47886757824

- Linux SQLite suite: 41 passed, 5 skipped, 1 dependency deprecation warning.
- Windows SQLite suite: 41 passed, 5 skipped, 1 dependency deprecation warning.
- Separate PostgreSQL 16 integration job: all 5 integration tests passed, including encrypted backup and restore into an isolated PostgreSQL 16 database.
- Python compilation, JavaScript syntax validation, both Docker image builds and full PostgreSQL Compose health smoke passed; runtime API connected as `holding_app`.
- Windows runner executed `scripts/run_windows.ps1` with an isolated SQLite database and verified authenticated health, dashboard HTML and required auth/contract OpenAPI routes.
- Self-contained Windows PyInstaller EXE was built, started outside the source checkout, and passed authenticated health, SQLite creation, dashboard and OpenAPI route checks. Its ZIP and `SHA256SUMS.txt` were uploaded successfully.
- First-manager provisioning test verified the local `senior_manager` membership, password hash and non-disclosure of the password in CLI output.
- Backup/restore integration checks validate AES-GCM tamper detection, explicit overwrite confirmation, encrypted pre-restore safety backup, restored migration history, `holding_auth_lookup` SECURITY DEFINER ownership, forced RLS on `auth_sessions`, and `holding_app` function EXECUTE privilege.
- Windows regression checks confirm SQLite context exit closes connections and the backup/restore maintenance routines release file handles before replacement.
- Integration checks retain tenant/user RLS, contract approval, RFQ/PO, receipt/return, warehouse, account lockout, IP rate limit, HMAC throttle and own-session revocation coverage.
- Source manifest: 63 files verified. Clean extraction of the source ZIP also verified all 63 files.
- CI artifacts: `holding-smart-source-bundle` (ID `16091010371`), `holding-smart-source-manifest` (ID `16088858733`) and `holding-smart-windows-portable` (ID `16090186700`, 27,206,583 bytes), all expire 2027-01-06.

## Remaining limits and mandatory gates before pilot

1. Complete independent review and negative testing of per-user RLS, SECURITY DEFINER search paths, HMAC context rotation and account-provisioning grants.
2. Integrate organization SSO/MFA, account recovery and administrative session revocation. Independently validate the configured lockout thresholds and operational recovery process.
3. Define separate legal/finance/executive permission groups and delegation rules to match organizational policy. The current role ladder is a baseline, not a final segregation-of-duties matrix.
4. Extend audit coverage to every sensitive mutation and deploy independently retained WORM/off-site immutable logs plus a scheduled external checkpoint-retention job. PR #11 adds a per-company SHA-256 event chain covering the immutable row ID and UTC-normalized timestamp, bounded keyset-paginated verification, and a manager-authorized integrity endpoint. The endpoint returns the current `chain_head_event_id` + `chain_head` and accepts the same pair as `anchor_event_id` + `anchor_hash` when supplied from an independent external store; strict `valid=true` requires that trusted anchor. Historical pre-chain rows remain partial, and later unchained rows fail verification. PR #11 was merged on 2026-12-07; merge commit `cf391a8a8d7ad1b2d4258d5ce41cfb478d77d5e2` passed CI run `47907034133`. External WORM/off-site retention and scheduled external checkpoint export/replay remain unimplemented and mandatory before production.
5. Complete secure attachment operations, malware scanning, encryption at rest, key management/rotation and controlled downloads. Existing encrypted contract document storage is not an independent security review.
6. Complete standardized product/SKU records, unit conversion, serial/batch traceability, goods inspection, stock issue/transfer/adjustment, stocktaking and inventory valuation controls.
7. Implement scheduled encrypted off-site PostgreSQL backup retention, recurring recovery drills, failover and monitoring. Manual encrypted backup/restore is implemented and CI-tested, but production scheduling, off-site policy and DR exercises remain required.
8. Complete production TLS/reverse proxy, secrets manager, connection pooling, dependency scanning, penetration testing, browser E2E coverage and Windows native service/installer testing.
9. Run realistic load tests for the expected 500+ users before committing to production sizing.

## Explicit development limitations

- The direct SQLite development path is unauthenticated unless explicitly enabled; never expose it to untrusted networks.
- A manager can currently satisfy legal or finance approval thresholds, but each stage requires a distinct account. Separate permission groups and delegated approvals are not complete.
- HMAC-based RLS, login-throttling key derivation, account-enumeration response parity, account-owned session revocation and trigger enforcement are validated by CI but still need independent security review and attack simulation.
- IP throttling currently uses the ASGI client peer address (`request.client.host`). Behind a production reverse proxy, configure Uvicorn to trust only the known proxy hops and ensure untrusted forwarded headers are stripped; otherwise legitimate users may share the proxy's IP bucket.
- Audit triggers prevent ordinary UPDATE/DELETE, and PR #11 adds SHA-256 per-company hash chaining for new events, including the row ID and timestamp. The manager integrity endpoint verifies in bounded 256-row keyset pages. It requires an externally stored `(chain_head_event_id, chain_head)` checkpoint for strict `valid=true` and can detect deletion or alteration of the anchored tail event when that checkpoint is supplied. Without a scheduled external WORM/off-site process that stores and replays checkpoints, the database cannot prove its tail has not been truncated or protect against a privileged administrator rewriting the complete store.
- Dashboard bearer tokens are held in page memory; reloading requires signing in again in authenticated mode.
- SQLite backup/restore covers local development and releases file handles before replacement on Windows. PostgreSQL manual encrypted backup/guarded restore is implemented and CI-tested; automated scheduling, off-site retention, separate attachment-volume backup, key escrow/rotation and recurring DR drills still require deployment-specific operations.
- The portable Windows executable is a single-machine SQLite demo/development package. It binds only to loopback and stores its local database, documents and secrets under the current user's LOCALAPPDATA. It is not a multi-company PostgreSQL install and does not provide a Windows service, TLS, code signing or organization SSO/MFA.
- Linux and Windows CI validate the source launcher and self-contained portable EXE. Native Windows service/MSI installation, code signing, production ACLs and host recovery remain unvalidated.
- Passing CI does not mean the product is production-ready or certified.

## Contract workflow invariants

- Approval decisions are tied to a contract version.
- Approval order is legal, finance, then executive.
- Rejection returns the contract to draft; resubmission requires a new version.
- A new version invalidates prior approval.
- The authenticated version author cannot approve their own version.
- One account cannot approve more than one stage of a given version.
- Archiving requires current-version approval.
- The database prevents adding a new version after archive.

## RFQ and purchase-order invariants

- RFQ states are open, closed, awarded or cancelled.
- Only open RFQs accept quotations.
- Award is manager-authorized and occurs once.
- A quotation can produce at most one purchase order.
- Purchase-order items are immutable after issue.
- Order issue requires item total to equal the source quotation.
- Receipt line quantity cannot exceed its associated order-item quantity.
- Return line quantity cannot exceed the quantity on its associated receipt line.
- Database triggers enforce these receipt/return quantity and monetary invariants even when the public API is bypassed.


## Latest merged audit-chain verification — 2026-12-07

PR #11 was merged on 2026-12-07 at `cf391a8a8d7ad1b2d4258d5ce41cfb478d77d5e2`. CI run #47907034133 on that exact merge commit passed Linux/SQLite/Docker, PostgreSQL 16 integration and Windows smoke/portable packaging: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47907034133.

The Windows portable app started on the Windows CI runner and passed authenticated health, dashboard HTML, required API routes and isolated SQLite checks. The portable manifest verified 969/969 files. The source manifest verified 66/66 files. Passing CI validates the tested code paths; it is not an independent security certification or approval for production data.

## Repository governance blocker

The `main` branch currently has no branch-protection rules and required status checks are disabled. Before further production changes are merged, connect an authenticated GitHub browser session and enable protection requiring pull requests and successful Linux, PostgreSQL and Windows checks. The connected GitHub API integration in this session can inspect branch protection but does not expose a mutation operation for it.


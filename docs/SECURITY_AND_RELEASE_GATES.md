# Current security gate — Candidate167 — 2026-12-29

- Candidate167 adds ClamD `INSTREAM` scanning before document write-intent/persistence for single uploads, exact-duplicate preflight, batch uploads, extracted ZIP entries, and generated DOCX/PDF files.
- Production/staging require a healthy scanner. `FOUND` is blocked with HTTP 422; missing/unresponsive/erroring scanner is blocked with HTTP 503. Audit records the SHA-256 and safe metadata; infected bytes are discarded, not stored in a quarantine vault.
- Compose keeps ClamAV on the private application network; TCP 3310 is not published to the host. The scanner daemon TCP protocol has no authentication/encryption, so the endpoint must remain private and must never be exposed to untrusted networks.
- Fake-daemon/protocol tests do not establish engine health, up-to-date signatures, EICAR detection, Docker operation, false-positive rate or production readiness. Those remain open release gates.

# Security and release gates

## Current verified status — 2026-12-12, unified R3 integration candidate

- Candidate branch: `integration/holding-smart-r3-combined-2026-12-12`; PR #90; source commit before this change: `fbb34d90ec5dda277426f11d0dc5fcb52ba54b2c`.
- The unified R3 candidate CI run #892 passed Linux, PostgreSQL 16 and Windows jobs. Linux and Windows each reported 176 passed, 27 skipped and 1 warning; PostgreSQL 16 integration and Docker Compose runtime smoke passed; Windows Portable EXE build and out-of-checkout smoke passed.
- R3 includes transaction-scoped idempotency for contract version creation, supplier creation and purchase-order item addition, plus the prior RFQ/quotation, award, issue, receipt, return and stock-transfer operations already present in the integration history.
- Candidate 064 adds transaction-scoped idempotency for `POST /api/contract-requests`; both SQLite concurrent replay and PostgreSQL concurrent replay tests are included. The new commit must pass a new complete CI run before its result is considered verified.
- PR #90 remains open and is not merged into `main`. The unified tree is a development/pre-pilot candidate. Do not use it with confidential live organizational data or treat passing CI as security certification.

## Open release gates

1. Complete an independent code and security review of PR #90 and address every finding before merge.
2. Extend idempotency selectively to remaining high-impact state-changing operations, including contract amendments, obligation creation/assignment, review decisions, request-to-contract conversion and document/signature submission, only where the operation semantics support a stable replay response. Use route-specific payload fingerprints, transaction boundaries, RLS-aware concurrency tests and a transactional outbox where external side effects exist.
3. Run representative load, soak and performance tests for the expected 500+ users and more than 20 companies; CI smoke/integration jobs do not demonstrate this capacity.
4. Complete SSO/MFA, account recovery and production identity lifecycle requirements.
5. Configure production TLS/reverse proxy, secrets management/rotation, database connection pooling and least-privilege infrastructure.
6. Establish independent/off-site immutable (WORM) audit retention and external chain-head anchoring.
7. Schedule encrypted backups off-site, escrow/rotate keys and perform restore plus disaster-recovery drills, including the separate encrypted document volume.
8. Complete independent security review, penetration testing, dependency/vulnerability review and browser E2E testing.
9. Complete business UAT, operational runbooks, monitoring/alerting and a real installation/deployment rehearsal.
10. If required by business scope, complete lot/batch/serial/expiry traceability, transfer approval/cancellation, in-transit custody, partial destination receipt, issue/consumption, adjustments, stocktaking, reservations and valuation.

## Historical status — baseline before 2026-12-10 (superseded)

This is a development and pre-pilot codebase. It is **not approved for production or confidential organizational data**. Historical decisions and earlier CI records below this heading must be interpreted in their original date context; use the latest Candidate 064 and GitHub PR #90 records for current implementation status.
## Implemented security baseline

- Passwords are hashed with PBKDF2-HMAC-SHA256 and per-password random salts.
- Login issues a high-entropy opaque bearer token; only its SHA-256 digest is stored server-side.
- Sessions expire after 12 hours and can be revoked by logout.
- An authenticated user can revoke all active sessions belonging to their own account across all company memberships using `POST /api/auth/logout-all`; the dashboard requires explicit confirmation. Other users’ sessions are unaffected.
- A senior_manager can list only the selected company's members and same-company roles; active-session counts are returned only when disclosure is permitted, while cross-company status and counts are not exposed. The manager can revoke active sessions only for a single-company member. Self-revocation and cross-company accounts are rejected; successful revocation records a minimal company audit event. PostgreSQL uses narrowly granted SECURITY DEFINER functions and does not grant the runtime role direct session-table read/update permissions.
- PostgreSQL implements this through a `SECURITY DEFINER` function that validates the signed user context against the target account ID. The runtime application role receives EXECUTE only and no direct UPDATE permission on `auth_sessions`.
- PostgreSQL maintenance tooling creates custom-format `pg_dump` archives encrypted with streaming AES-256-GCM and an independent 32-byte key. Restore verifies decryption/archive integrity, requires explicit overwrite confirmation and creates a separate encrypted backup of the current target before applying changes in one PostgreSQL transaction.
- Backup file permissions are platform-specific: POSIX backup files are mode `0600`; Windows relies on the destination folder’s NTFS ACL and requires restricted access. The database archive does not include the separate encrypted contract-document volume or external key material.
- Persistent failed-login throttling counts attempts by normalized email and client IP: 5 account failures or 20 IP failures in a 15-minute window trigger a 15-minute lockout.
- Account-specific lockout is intentionally indistinguishable from invalid credentials: both return the same generic HTTP 401 response without `Retry-After`. Only the shared IP-wide limit returns HTTP 429 with `Retry-After`.
- Unknown/inactive accounts still execute dummy PBKDF2-HMAC-SHA256 verification with the same work factor as a stored password hash to reduce timing-based account enumeration.
- Only domain-separated HMAC-SHA256 identifiers are stored for throttle buckets, derived from `HOLDING_RLS_SECRET`; raw email addresses and IP addresses are not persisted. Successful login clears the account counter only and leaves the shared IP bucket intact.
- Company memberships and role thresholds are checked server-side for contract, template, supplier, RFQ, quotation, purchase-order, receipt, return, warehouse, stock-unit, stock-item, item-UOM and inventory endpoints.
- Roles currently available: `user`, `specialist`, `manager`, `senior_manager`.
- Authenticated creator and approver attribution is derived from the server-validated session.
- An authenticated version creator cannot approve that same version.
- An authenticated user cannot approve more than one stage of the same contract version; subsequent stages require distinct accounts.
- Approval stage order and version binding are enforced. Archiving additionally requires a signed-copy document bound to the current approved version and independent acceptance of every signature-evidence item for that version. The evidence register hashes the stored document and records signer/authority declarations, but does not independently prove legal authority or cryptographic authenticity of an electronic signature.
- Main contract and commercial mutations write audit events. SQLite and PostgreSQL block ordinary audit event UPDATE/DELETE; the app role lacks UPDATE/DELETE rights on audit events.
- PostgreSQL SQL migrations are ordered, protected with an advisory lock and checksum-verified.
- PostgreSQL Compose uses distinct database administrator, migration-owner, auth-lookup (NOLOGIN), account-provisioner and runtime application roles. The runtime app role is a non-superuser, has no BYPASSRLS, does not own application tables and has no schema CREATE privilege. Account creation is isolated in the temporary `account-provisioner` service.
- PostgreSQL RLS is enabled and forced on the main business and identity tables: contracts, templates, contract versions/approvals, suppliers, RFQs/invitations/quotations, purchase orders, purchase-order items, receipt headers and item allocations, return headers and item allocations, audit events, users, company memberships, sessions, warehouses, stock units, stock items, item-specific UOM conversions, stock-transfer headers and stock-transfer items.
- Business RLS policies require a signed, transaction-local company/user context. Identity/session RLS requires a separately signed user-only context. Private SECURITY DEFINER functions verify short-lived proofs; the HMAC key is held in a private database schema inaccessible to the runtime app role.
- PostgreSQL row locks serialize contract approval, purchase-order issue, item registration, delivery allocation and return allocation.
- Receipt allocations are bound to order items and receipts; total received quantity cannot exceed ordered quantity. Return allocations are bound to a receipt item and the same receipt; returned quantity cannot exceed quantity received on that receipt line.
- API validation and database triggers verify allocation amount against fixed-point quantity and ordered unit price.
- Purchase orders require at least one item and exact equality between line-item total and the source quotation amount before issue.
- RFQs have a bounded lifecycle (open, closed, awarded, cancelled). A manager can award one submitted quotation and the RFQ status update plus PO creation share a transaction. A database unique index prevents reuse of one quotation for multiple POs.
- Dashboard receipt/return allocation forms allow quantity entry per available line, calculate monetary values automatically, and display the remaining quantity available for return.
- Company-scoped warehouse directory enforces unique codes and one default warehouse per company. New receipts must select an active warehouse from the same company; a PostgreSQL trigger also checks this association.
- Migration 026 adds company-scoped SKU/product records, dimension-checked units and exact item-specific UOM ratios. Purchase-order lines may link a product and an approved item-unit conversion; PostgreSQL foreign keys, a write trigger and RLS enforce company/item/UOM consistency. Historical free-text purchase-order lines remain valid. Inventory projects linked items into the product base unit without rewriting receipt/return quantities.
- Migration 029 adds immutable company-scoped warehouse transfers. The API and PostgreSQL trigger check active same-company warehouses, catalog-item ownership and accepted/non-returned source availability; transfer lines are stored in base units and the inventory projection includes inbound/outbound movements. PostgreSQL RLS is enabled and forced on transfer headers and lines.
- Remaining warehouse work is serial/batch/expiry traceability, issue/consumption, adjustment, stocktaking and inventory valuation.

## Latest database and release verification — 2026-12-08

GitHub Actions run #47908218230 on application-source commit `bcd7641df2599b519567812316e9d578a46e7210` completed successfully; the documentation-only merge `6bb99d0` was independently rechecked in run #47913830710:
https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47908218230

- Linux/SQLite: 52 passed, 5 skipped, 1 warning.
- Windows/SQLite: 52 passed, 5 skipped, 1 warning.
- PostgreSQL 16 integration and encrypted backup/guarded restore: successful.
- Docker Compose startup and health smoke: successful; runtime API connected as `holding_app`.
- Windows portable PyInstaller executable ran outside the source checkout on the Windows CI runner; authenticated health, SQLite creation, dashboard and API routes passed.
- Source manifest: 67 files verified with no missing files or hash mismatches.
- Windows portable manifest: 969 files verified with no missing files or hash mismatches.
- CI artifacts: `holding-smart-windows-portable` (ID `16099782585`), `holding-smart-source-bundle` (ID `16099266890`) and `holding-smart-source-manifest` (ID `16100010457`), all expire 2027-01-06.
- A separate isolated local recheck ran the non-PostgreSQL SQLite suite: 52 passed, 0 skipped, 0 failed. Authenticated manager login, contract/supplier creation and local audit-chain verification also passed. Local testing does not replace the PostgreSQL CI job or execution on the user's own infrastructure.

The source and portable bundles are runnable evaluation artifacts. The Windows ZIP is a local SQLite/loopback package; PostgreSQL/Compose is CI-tested but is not deployed to the user's infrastructure. This evidence does not approve production use or confidential organizational data.

## Remaining limits and mandatory gates before pilot

1. Complete independent review and negative testing of per-user RLS, SECURITY DEFINER search paths, HMAC context rotation and account-provisioning grants.
2. Integrate organization SSO/MFA and account recovery. Company-scoped senior-manager session revocation is implemented in main; independently review its RLS/SECURITY DEFINER boundary and validate lockout thresholds and operational recovery process.
3. Define separate legal/finance/executive permission groups and delegation rules to match organizational policy. The current role ladder is a baseline, not a final segregation-of-duties matrix.
4. Extend audit coverage to every sensitive mutation and deploy independently retained WORM/off-site immutable logs plus a scheduled external checkpoint-retention job. PR #11 adds a per-company SHA-256 event chain covering the immutable row ID and UTC-normalized timestamp, bounded keyset-paginated verification, and a manager-authorized integrity endpoint. The endpoint returns the current `chain_head_event_id` + `chain_head` and accepts the same pair as `anchor_event_id` + `anchor_hash` when supplied from an independent external store; strict `valid=true` requires that trusted anchor. Historical pre-chain rows remain partial, and later unchained rows fail verification. PR #11 was merged on 2026-12-07; merge commit `cf391a8a8d7ad1b2d4258d5ce41cfb478d77d5e2` passed CI run `47907034133`. External WORM/off-site retention and scheduled external checkpoint export/replay remain unimplemented and mandatory before production.
5. Complete secure attachment operations, malware scanning, encryption at rest, key management/rotation and controlled downloads. Existing encrypted contract document storage is not an independent security review.
6. Validate the candidate product/SKU and UOM-conversion slice on PostgreSQL 16 and complete serial/batch traceability, stock issue/consumption, adjustment, stocktaking and inventory valuation controls; validate migration 029 and transfer concurrency on PostgreSQL 16.
7. Implement scheduled encrypted off-site PostgreSQL backup retention, recurring recovery drills, failover and monitoring. Manual encrypted backup/restore is implemented and CI-tested, but production scheduling, off-site policy and DR exercises remain required.
8. Complete production TLS/reverse proxy, secrets manager, connection pooling, dependency scanning, penetration testing, browser E2E coverage and Windows native service/installer testing.
9. Run realistic load tests for the expected 500+ users before committing to production sizing.

## Explicit development limitations

- The direct SQLite development path is unauthenticated unless explicitly enabled; never expose it to untrusted networks.
- A manager can currently satisfy legal or finance approval thresholds, but each stage requires a distinct account. Separate permission groups and delegated approvals are not complete.
- HMAC-based RLS, login-throttling key derivation, account-enumeration response parity, account-owned session revocation and trigger enforcement are validated by CI but still need independent security review and attack simulation.
- Company-scoped administrative session revocation is in PR #38. PostgreSQL 16 integration passed in CI run 48356130222; the full Linux/Windows run for the same head is still being completed. Independent security review and attack simulation remain mandatory before production use.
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


## Historical audit-chain merge verification — 2026-12-07

PR #11 introduced migration `012_audit_hash_chain.sql` and the per-company SHA-256 chain, then merged at `cf391a8a8d7ad1b2d4258d5ce41cfb478d77d5e2`. CI run #47907034133 validated that merge at the time: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47907034133. The 66-file source-manifest count in the historical PR11 record belongs to that earlier artifact; the current verified source bundle is 67/67 and is recorded above.

## Repository governance blocker

The latest available repository governance check reported that `main` had no enforced branch protection or required status checks. The current connected GitHub API returns HTTP 403 (`Resource not accessible by integration`) for the branch-protection endpoint, so I cannot verify or change those settings through this connection. The repository metadata shows the signed-in repository owner has admin permission, but a separate authenticated GitHub browser session still needs to be connected before enabling pull-request-only updates and required Linux, PostgreSQL and Windows checks.



## Receiving quality control — historical implementation notes; now shipped in main

Migrations `026` to `029` ship the catalogue/UOM, receipt-line quality disposition, supplier-return quality gate and same-company warehouse transfers. New receipt lines begin as pending; only accepted lines contribute to usable on-hand stock. Quarantined and rejected quantities remain excluded. PostgreSQL migration `027_receipt_quality_inspection.sql` adds constrained status/note/inspector/time columns, a database trigger for valid status changes and a tenant-scoped index. Existing receipt lines default to accepted to preserve deployed stock balances. SQLite startup adds equivalent additive fields and a transition trigger. The specialist-authorized API writes an append-only audit event for every disposition change.

Main CI runs #647 and #648 cover the shipped PostgreSQL 16 implementation. PR #51 adds the separate transfer concurrency regression. These controls remain development/pre-pilot until independent security review, load/performance testing, UAT and production deployment gates are completed.


## Warehouse transfer implementation — shipped in main; later concurrency test in PR #51

Posted transfers move catalog stock between two active warehouses in one company. The transaction locks the participating warehouse rows in deterministic ID order on PostgreSQL, checks that accepted and non-returned inventory is sufficient, writes immutable transfer headers and lines with product identity snapshots, and emits an audit event. PostgreSQL migration `029_stock_warehouse_transfers.sql` enables and forces tenant RLS on both tables and has database triggers for warehouse ownership/activity, item ownership/activity, stock sufficiency, and immutability. SQLite initialization adds corresponding company constraints and stock-sufficiency/immutability triggers. Supplier returns use the same source-warehouse lock before receipt-line locking to serialize the reduction of accepted stock against transfers. PostgreSQL 16 integration is validated in main CI runs #647 and #648. PR #51 separately adds the concurrent transfer race test. The remaining gates include other stock-movement races, representative load/performance testing, independent security review and production UAT.


## Least-privilege hardening — contract obligation assignment lookup

Migration `031_restrict_obligation_lookup_privileges.sql` removes the table-wide SELECT grant previously used by the non-login `holding_auth_lookup` SECURITY DEFINER owner for assignment/offboarding checks. It grants column-level SELECT only on `company_id`, `assigned_user_id`, and `status`, which are the fields read by those guard functions. It does not grant access to obligation titles, descriptions, reminder details, or resolution notes. PostgreSQL 16 integration asserts that table-wide SELECT and `title` access are denied while the three required column privileges remain available. This is a least-privilege hardening step, not a replacement for independent RLS/security review.

### Candidate 067 — Idempotent conversion of an approved request to a draft contract

The `POST /api/contract-requests/{request_id}/create-contract` flow uses the shared transaction-scoped idempotency store with operation scope `contracts.request.convert`. The canonical fingerprint includes company, source request, template, contract number and title. Same-key/same-payload retries replay HTTP 201; same-key/different-payload retries return HTTP 409. Contract creation, version-1 snapshot, request linkage, both audit records and the stored replay response commit atomically. SQLite uses its existing immediate transaction; PostgreSQL locks the source request row before claiming the idempotency key. SQLite replay/mismatch and PostgreSQL concurrent replay tests are included. The commit must pass a fresh full CI run before this behavior is considered verified.

### Candidate 069 — Idempotent contract-request review transitions

`start-review` and `decision` now use the shared transaction-scoped idempotency store with operation scopes `contracts.request.start_review` and `contracts.request.decision`. Authorization and request existence are checked before key claim; key claim is intentionally performed before transition-state validation so a committed retry replays its original response. State mutation, audit event and stored HTTP 200 response commit atomically. PostgreSQL row locking serializes concurrent retries; SQLite uses its immediate transaction. The dashboard persists pending keys per request/action and disables submit controls. SQLite replay/mismatch and PostgreSQL same-key concurrency tests cover both operations.

### Candidate 071 — Idempotent contract workflow submission and staged approvals

`POST /api/contracts/{contract_id}/submit` and `POST /api/contracts/{contract_id}/approvals` use the transaction-scoped idempotency store with scopes `contracts.submit_for_approval` and `contracts.approval.record`. The fingerprints include tenant, contract, current version and, for decisions, stage, effective authenticated approver identity, decision and comment. Authorization and contract existence are checked before claim; claim precedes lifecycle-state validation. Row lock, business mutation/approval ledger, append-only audit and stored response commit atomically. Same-key/same-input returns the stored HTTP 200; changed fingerprints return HTTP 409. PostgreSQL concurrent submit and legal-approval tests plus full stage completion are included.


## Candidate161 — PostgreSQL identity guard for contract-signature review — 2026-12-27

Migration `048_contract_signature_review_identity_guard.sql` extends the existing immutable signature-review gate. The trigger now requires the supplied company and reviewer identity to match the signed PostgreSQL session, obtains canonical active-account email through the restricted identity helper, and allows only `manager` or `senior_manager` memberships for that signed company. It remains `SECURITY INVOKER` so membership RLS is evaluated as the application role. Current approved version, active contract, evidence-to-contract/version binding, reviewer/recorder independence and contract row locking remain enforced.

PostgreSQL direct-SQL regressions cover a forged reviewer email, a specialist-role attempt, and canonicalization of a valid manager email. These tests are in the PostgreSQL 16 CI selection; they have not run in the current local environment. The earlier Dropbox Paper Candidate159 rev2 record referred to migration 048, but its exact source/binary was unavailable in the recovered source tree. Candidate161 is therefore a new forward-only implementation, not a byte-identical restoration. Before any database upgrade, inspect `schema_migrations` and compare the stored checksum for this migration; the runner must stop on mismatch. GO-LIVE remains NO-GO pending exact-head CI and release gates.


## Candidate162 — جلوگیری از shadow شدن آزمون‌ها — 2026-12-27

ممیزی AST چهار تابع pytest را پیدا کرد که به‌دلیل نام تکراری در همان ماژول، تعریف قبلی‌شان هنگام import جایگزین می‌شد. سناریوهای ازدست‌رفته بازیابی و نام‌گذاری شدند. یک تست integrity دائمی نام‌های `test_*` را در scope ماژول و کلاس بررسی می‌کند. در یک سناریوی batch بازیابی‌شده، assertion ترتیب لیست اسناد با تطبیق مجموعه شناسه‌ها اصلاح شد، زیرا endpoint ترتیب ورودی را تضمین نمی‌کند. 39 تست محلی در گروه integrity/documents/migration policy موفق شدند. PostgreSQL16 و exact-head CI هنوز اجرا نشده‌اند؛ این اصلاح، گواهی امنیت یا آمادگی تولید نیست.


## Candidate168 — مرز شبکه scanner و smoke واقعی

- پیکربندی: clamav عضو شبکه اختصاصی malware_scan است؛ holding-smart تنها API عضو default + malware_scan است؛ port 3310 host-published نیست؛ network برای FreshClam egress محدود نشده است.
- Runtime gate باز: اجرای واقعی Docker/ClamAV و smoke EICAR باید روی exact Candidate168 head انجام و خروجی/نسخه signature database ثبت شود. تست fake daemon و harness به‌تنهایی engine runtime را ثابت نمی‌کنند.
- Quarantine vault واقعی، ظرفیت RAM، false-positive، backup/restore، penetration test و UAT سازمانی همچنان release gate هستند.

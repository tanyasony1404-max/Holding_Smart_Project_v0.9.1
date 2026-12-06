# Security and release gates

## Current status

This is a development and pre-pilot codebase. It is **not approved for production or confidential organizational data**. The Windows direct-run path uses SQLite unless `DATABASE_URL` is set. Docker Compose uses PostgreSQL 16, separate bootstrap/migrator/auth-lookup/provisioner/app roles, and authentication by default.

The PostgreSQL 16 CI pipeline now validates database bootstrap, migration checksums, signed tenant context, cross-company RLS isolation, a contract/commercial flow, and a complete Compose startup smoke test. Passing CI is not security certification or production-readiness approval.

## Implemented security baseline

- Passwords are hashed with PBKDF2-HMAC-SHA256 and per-password random salts.
- Login issues a high-entropy opaque bearer token; only its SHA-256 digest is stored server-side.
- Sessions expire after 12 hours and can be revoked by logout.
- Company memberships and role thresholds are checked server-side for contract, template, supplier, RFQ, quotation, purchase-order, receipt and return endpoints.
- Roles currently available: `user`, `specialist`, `manager`, `senior_manager`.
- Authenticated creator and approver attribution is derived from the server-validated session.
- An authenticated version creator cannot approve that same version.
- An authenticated user cannot approve more than one stage of the same contract version; subsequent stages require distinct accounts.
- Approval stage order and version binding are enforced; archive requires approval of the current version.
- Main contract and commercial mutations write audit events. SQLite and PostgreSQL block ordinary audit event UPDATE/DELETE with database triggers and the app role lacks UPDATE/DELETE rights on audit events.
- PostgreSQL SQL migrations are ordered, protected with an advisory lock, and checksum-verified; an already-applied migration cannot silently change.
- PostgreSQL Compose uses distinct database administrator, migration-owner, auth-lookup (NOLOGIN), account-provisioner and runtime application roles. The runtime app role is a non-superuser, has no BYPASSRLS, does not own application tables and has no schema CREATE privilege. Account creation is isolated in the temporary `account-provisioner` service.
- PostgreSQL RLS is enabled and forced on the main business and identity tables: contracts, templates, contract versions/approvals, suppliers, RFQs/invitations/quotations, purchase orders, purchase-order items, receipt headers and item allocations, return headers and item allocations, audit events, users, company memberships and sessions.
- Business RLS policies require an HMAC-signed, transaction-local context containing company ID and authenticated user ID. Identity/session RLS requires a separately signed user-only context. Both short-lived proofs are checked by private SECURITY DEFINER functions; the HMAC key is stored in a private database schema inaccessible to the runtime app role.
- PostgreSQL row locks serialize contract version/approval, purchase-order issue, item registration, delivery allocation and return allocation.
- Receipt allocations are bound to an order item and a receipt; total received quantity cannot exceed the ordered quantity. Return allocations are bound to an item on the same receipt; total returned quantity cannot exceed the received quantity for that receipt line.
- API validation and PostgreSQL triggers verify line amounts against ordered unit prices and fixed-point quantities.
- Purchase-order line items store fixed-point quantities (milli-units), unit, unit price and rounded line amount. A purchase order cannot be issued unless it has at least one item and item totals exactly match the source quotation amount.
- RFQs have a bounded lifecycle: open → closed/cancelled or awarded. A manager can award one submitted quotation to create the purchase order; the RFQ status update and order creation share a transaction. A database unique index prevents one quotation from creating multiple purchase orders.

## Database verification performed

GitHub Actions run #220 completed successfully for the PostgreSQL 16 schema including the one-award migration; the latest RFQ lifecycle changes are covered by runs #221–#225:

- SQLite/development test job: 18 passed, 2 skipped (PostgreSQL-only cases), 1 dependency deprecation warning.
- PostgreSQL 16 job: bootstrap roles, apply the seven ordered SQL migrations and run end-to-end contract/commercial integration tests under the non-superuser app role.
- The account-provisioner role has only account SELECT/INSERT and the specific identity sequence permissions it needs; it has no UPDATE/DELETE, schema DDL, or session-table access.
- RFQ integration tests verify one-time award and duplicate purchase-order prevention.
- Direct SQL without tenant context returns no business rows.
- Forged unsigned tenant context returns no business rows.
- Valid signed context is limited to the matching company.
- The runtime application cannot read the private HMAC signing-key table.
- Full Docker Compose smoke starts PostgreSQL, completes bootstrap/migrations, serves the health endpoint with authentication required and confirms the running API connection uses `holding_app`.
- Docker image build, Python compilation and dashboard JavaScript syntax check pass.

See the exact run: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47700634071

## Database status and remaining limits

- SQLite remains available for direct Windows/Python development; its database is not a production substitute.
- PostgreSQL RLS protects the main business tables and the identity/session tables. The narrow `holding_auth_lookup` NOLOGIN role owns the SECURITY DEFINER functions; the app role sees only the authenticated user's membership rows and uses those functions for password lookup, session validation and logout.
- The app role cannot create accounts or read password hashes/session rows. Account provisioning uses a separate, short-lived `holding_provisioner` service role with narrowly scoped SELECT/INSERT and identity-sequence access; this management path still needs production governance and audit review.
- The RLS signing key is supplied to the API process via environment configuration. A production secrets manager, key rotation procedure and coordinated signing-key rollover are not yet implemented.
- A production pooler, TLS policy, role rotation and encrypted backup/restore drills are not signed off.

## Mandatory before organizational pilot

1. Complete independent review and negative testing of the per-user RLS policies, SECURITY DEFINER search paths, HMAC context rotation and account-provisioning grants.
2. Integrate the organization's identity provider/SSO and MFA; implement account recovery, rate limiting, brute-force protections and administrative session revocation.
3. Extend the current self-approval/distinct-approver controls with policy-specific legal/finance/executive permission groups and delegation rules.
4. Extend audit coverage to every sensitive mutation and add independently retained WORM/tamper-evident storage, signed hash-chain verification and retention jobs.
5. Add secure document/attachment storage, malware scanning, encryption at rest, key management/rotation and controlled downloads.
6. Complete warehouse/inventory records, unit conversion rules, serial/batch traceability, goods inspection and stock movement controls.
7. Implement encrypted PostgreSQL backup/restore, off-site retention, recovery drills and monitoring.
8. Complete TLS/reverse-proxy hardening, secrets management, connection pooling, dependency scanning, penetration testing, browser end-to-end testing and Windows service installation.

## Explicit development limitations

- The direct SQLite development path is unauthenticated unless explicitly enabled; never expose it to untrusted networks.
- The role ladder is a first RBAC baseline. A manager can satisfy legal or finance approval thresholds, but a different authenticated account is required for each stage of the same version. Separate permission groups for legal and finance are not implemented. Purchase-order creation/award and order issue require manager role; the RFQ award path updates RFQ status atomically and prevents duplicate quotation awards.
- RLS policies use a signed HMAC tenant context and a private key in PostgreSQL. This is verified against the CI PostgreSQL role and test cases, but independent security review and attack simulation are still required.
- Audit triggers block ordinary UPDATE/DELETE, but do not protect against a privileged database administrator who can alter triggers, schema or storage. Independent WORM retention and cryptographic audit-chain evidence remain.
- The dashboard keeps the bearer token in page memory only. Reloading the page requires signing in again when authentication is mandatory.
- SQLite backup/restore tools cover local development. PostgreSQL `pg_dump` creation is documented; operational restore, retention and disaster recovery are not yet packaged or verified.
- Compose startup smoke and PostgreSQL CI pass. A full organization-specific Windows installation, production deployment and load test at the anticipated 500+ users have not been performed.

## Contract workflow invariants

- Approval decisions are tied to a specific contract version.
- Approval order is legal, finance, then executive.
- A rejected contract returns to draft; resubmission requires a new version.
- A new version clears approval of the previous version.
- The version author cannot approve their own version in authenticated mode.
- One authenticated account cannot approve multiple stages of the same version.
- Archiving requires approval of the current version.
- The database blocks inserting a new version after archive.


## RFQ and quotation award invariants

- RFQ lifecycle states are `open`, `closed`, `awarded`, `cancelled`.
- Only open RFQs accept new quotations.
- Only a manager or senior manager can close/cancel an RFQ or create a purchase order from a quotation.
- Creating the purchase order locks the RFQ row, verifies that the quotation is submitted and the RFQ is open, creates the draft PO and changes RFQ to `awarded` in the same transaction.
- PostgreSQL has a partial unique index on non-null `purchase_orders.quotation_id`; SQLite has the corresponding unique index.
- A quotation can be awarded once and an RFQ can only be awarded once. Failed/duplicate attempts leave the RFQ and PO register unchanged.

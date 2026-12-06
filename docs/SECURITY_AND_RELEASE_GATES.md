# Security and release gates

## Current status

This is a development and pre-pilot codebase. It is **not approved for production or confidential organizational data**. The Windows direct-run path uses SQLite unless `DATABASE_URL` is set. Docker Compose uses PostgreSQL 16 and enables authentication by default.

The codebase now contains a PostgreSQL connection adapter, a checksum-verified SQL migration runner, and a PostgreSQL 16 integration CI job. Passing CI is not a security certification or production-readiness decision.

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
- Main contract and commercial mutations write audit events. SQLite and PostgreSQL block ordinary audit event UPDATE/DELETE with database triggers.
- PostgreSQL SQL migrations are ordered, protected with an advisory lock, and checksum-verified; an already-applied migration cannot silently change.
- PostgreSQL transactions use row locks for contract version/approval and purchase-order receipt/return state changes.

## Database status and limits

- SQLite remains available for direct Windows/Python development and its development backup utilities.
- Docker Compose runs PostgreSQL 16 with a persistent named volume.
- PostgreSQL integration CI verifies migration application/idempotency and exercises authentication, contract registration, template-driven creation, staged approval, suppliers, RFQ, quotation, purchase order, receipt, return and audit access.
- The PostgreSQL migration defines company-scoped constraints and database-side append-only triggers.
- **PostgreSQL RLS is not yet configured.** Company isolation is currently enforced by application authorization and relational constraints, not by database row-level policies.
- A production pooler, TLS policy, role separation for the application DB user and backup/restore drills are not yet signed off.

## Mandatory before organizational pilot

1. Implement and test PostgreSQL RLS policies using a server-controlled tenant context. Do not equate API `company_id` filtering with database-enforced tenant isolation.
2. Integrate the organization's identity provider/SSO and MFA; implement account recovery, rate limiting, brute-force protections and administrative session revocation.
3. Extend the current self-approval/distinct-approver controls with policy-specific legal/finance/executive permission groups and delegation rules.
4. Extend audit coverage to every sensitive mutation and add independently retained WORM/tamper-evident storage, signed hash-chain verification and retention jobs.
5. Add secure document/attachment storage, malware scanning, encryption at rest, key management/rotation and controlled downloads.
6. Complete purchase-order line items, quantities/units, inventory/warehouse receipts, partial deliveries, inspection and return workflows.
7. Implement encrypted PostgreSQL backup/restore, off-site retention, recovery drills and monitoring.
8. Complete TLS/reverse-proxy hardening, secrets management, connection pooling, dependency scanning, penetration testing, browser end-to-end testing and Windows service installation.

## Explicit development limitations

- The direct SQLite development path is unauthenticated unless explicitly enabled; never expose it to untrusted networks.
- The role ladder is a first RBAC baseline. A manager can satisfy legal or finance approval thresholds, but a different authenticated account is required for each stage of the same version. Separate permission groups for legal and finance are not implemented.
- PostgreSQL RLS is not yet active. A privileged application/database operator can bypass application-level company membership rules.
- SQLite/PostgreSQL audit triggers block ordinary UPDATE/DELETE, but do not protect against a privileged database owner who can alter triggers, schema or storage. Independent WORM retention and cryptographic tamper evidence remain.
- The dashboard keeps the bearer token in page memory only. Reloading the page requires signing in again when authentication is mandatory.
- The SQLite backup/restore helper is for local development. PostgreSQL backup creation can use `pg_dump`; operational restore and disaster recovery are not yet packaged or verified.
- Docker image build and PostgreSQL integration CI have passed. A full Docker Compose operator smoke test, Windows native execution test and production deployment have not yet been performed.

## Contract workflow invariants

- Approval decisions are tied to a specific contract version.
- Approval order is legal, finance, then executive.
- A rejected contract returns to draft; resubmission requires a new version.
- A new version clears approval of the previous version.
- The version author cannot approve their own version in authenticated mode.
- One authenticated account cannot approve multiple stages of the same version.
- Archiving requires approval of the current version.
- The database blocks inserting a new version after archive.

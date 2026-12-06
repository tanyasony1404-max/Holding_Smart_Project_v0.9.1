# Security and release gates

## Current status

This is a development and pre-pilot codebase. It is **not approved for production or confidential organizational data**. The default development mode intentionally preserves local unauthenticated testing. Set `HOLDING_SMART_AUTH_REQUIRED=true` to exercise protected mode, or `HOLDING_SMART_ENV=production` to make bearer authentication mandatory.

The current CI validates Python compilation, dashboard JavaScript syntax and the automated test suite. Passing CI is not a security certification or production readiness decision.

## Implemented security baseline

- Passwords are hashed with PBKDF2-HMAC-SHA256 and per-password random salts.
- Login issues a high-entropy opaque bearer token; only its SHA-256 digest is stored server-side.
- Sessions expire after 12 hours and can be revoked by logout.
- Company memberships and role thresholds are checked server-side for the contract, template, supplier, RFQ, quotation, purchase order, receipt and return endpoints.
- Roles currently available: `user`, `specialist`, `manager`, `senior_manager`.
- Authenticated creator and approver attribution is derived from the server-validated session, rather than trusting the caller-supplied actor label.
- An authenticated version creator cannot approve that same version.
- An authenticated user cannot approve more than one stage of the same contract version; subsequent stages require distinct accounts.
- Approval stage order and version binding remain enforced; archive requires approval of the current version.

## Mandatory before organizational pilot

1. Replace SQLite with PostgreSQL and implement reviewed, versioned migrations, tenant-safe constraints and row-level security (RLS); do not treat `company_id` filtering in this development database as an operational tenant boundary.
2. Integrate the organization's identity provider/SSO and MFA; implement password lifecycle, account recovery, rate limiting, brute-force protections and administrative session revocation.
3. Extend the currently implemented self-approval and distinct-approver controls with policy-specific legal/finance/executive role permissions, then test delegation/substitution policies.
4. Extend the current event coverage to every sensitive mutation and add an independently retained WORM/tamper-evident audit archive, signed hash chain, and tested retention/verification jobs.
5. Add secure document/attachment storage, malware scanning, encryption at rest, key management/rotation and controlled downloads.
6. Complete order line items, quantities, inventory/warehouse receipts, partial deliveries, inspection and return workflows.
7. Implement production backup/restore for PostgreSQL, encryption, off-site retention and recovery drills.
8. Complete deployment hardening, TLS/reverse proxy, secret management, monitoring, dependency scanning, penetration testing and browser end-to-end testing.

## Explicit development limitations

- Development mode is unauthenticated unless explicitly enabled; do not expose it to untrusted networks.
- The role ladder is a first RBAC baseline. The current `manager` role can satisfy both legal and finance approval thresholds; strict separation of duties is not yet implemented.
- SQLite is still the configured persistence layer. Authentication and membership tables are not a substitute for PostgreSQL RLS or audited migrations.
- The application records key contract/commercial mutations in an append-only SQLite audit table. SQLite triggers block normal UPDATE/DELETE, but this is not cryptographic tamper evidence or protection from a privileged database operator; independent/WORM retention and a signed hash chain remain.
- The dashboard keeps the bearer token in page memory only. Reloading the page requires signing in again when authentication is mandatory.
- The SQLite backup/restore helper is for local development. Stop the application before restore; it is not a production disaster-recovery plan.

## Contract workflow invariants

- Key contract and commercial mutations write append-only audit events with company, actor, entity, action, version/correlation identifiers and sanitized details. SQLite triggers block ordinary event UPDATE/DELETE operations; this is not WORM or protection against direct database administration.
- Manager-or-higher company members can query the company audit feed.
- Approval decisions are tied to a specific contract version.
- Approval order is legal, finance, then executive.
- A rejected contract returns to draft; resubmission requires a new version.
- A new version clears approval of the previous version.
- Archiving requires approval of the current version.
- The database blocks inserting a new version after archive.

# Project checkpoint — 2026-12-06

## Source of truth

- Repository: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- Branch: main
- Checkpoint source commit: 39990b74ce394994a9822d02e8a12901164338cb
- CI run: #79 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47692710440
- CI result: success
- Verified Python tests: 18 passed, 1 dependency deprecation warning
- Latest source/docs commit on main at checkpoint edit time: audit and security documentation follow-up runs #80/#81.
- Additional CI gates: compileall, node --check app/static/app.js, and docker build --tag holding-smart:ci . all passed.

This checkpoint describes the code at the source commit above. The checkpoint document itself is a new commit and will be validated by the subsequent CI run.

## Implemented and CI-validated

### Contracts
- Company-scoped contract registration and listing.
- Official/personal contract templates and contract creation from a selected template.
- Version snapshots and version listing.
- Ordered legal → finance → executive review.
- Rejected version must be revised before resubmission.
- Only the current approved version can be archived; archived contracts cannot receive new versions.
- In authenticated mode, authenticated user identity is used for creator and approver attribution.
- Authenticated contract creator cannot approve the same version.
- A different authenticated account is required for each approval stage of the same version.

### Commercial affairs
- Supplier registration/listing.
- RFQ creation with invited suppliers.
- Quotation submission only by invited suppliers.
- Quotation comparison.
- Purchase order creation from quotation and issue.
- Partial/full receipt with aggregate receipt amount capped at order amount.
- Return per receipt with amount capped at remaining returnable amount.
- Purchase order register includes amount, received balance, returns and outstanding receipt amount.

### Application and operations
- Persian RTL responsive dashboard with contract, template, supplier, RFQ, purchase-order, receipt and return workspaces.
- Login/logout UI for protected mode.
- Password hashing, opaque bearer sessions, 12-hour expiry and session revocation.
- Company membership and role checks for business endpoints.
- Append-only SQLite audit events for contract, template, supplier, RFQ, quotation, order, receipt and return mutations; manager-only company audit endpoint.
- Initial user provisioning helper with interactive password entry.
- Windows local launch helper.
- Dockerfile using a non-root runtime user and local Compose configuration.
- SQLite development backup, restore and integrity check scripts.
- .gitignore, .env.example, install instructions and security/release gates.

## Current local launch

Windows PowerShell from repository root:

    Set-ExecutionPolicy -Scope Process Bypass
    .\scripts\run_windows.ps1

Dashboard: http://127.0.0.1:8000/

Docker local development:

    Copy-Item .env.example .env
    docker compose up --build -d

For protected local mode, set HOLDING_SMART_AUTH_REQUIRED=true in the local .env before starting the container, then provision a user with:

    docker compose exec holding-smart python -m scripts.manage_users --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager

See README.md for full instructions.

## Not yet production-ready

- SQLite remains the active database; PostgreSQL, reviewed migrations and RLS are not implemented.
- SSO/MFA, account recovery, login rate limiting/lockout and administrative session management remain.
- The current role ladder permits manager-level users to fill legal or finance approval stage; distinct user accounts are enforced, but separate permission groups for those stages are not.
- Audit events are guarded against ordinary UPDATE/DELETE by SQLite triggers; external/WORM retention and cryptographic tamper evidence are not implemented.
- Secure attachment/document storage, malware scanning, encryption/key lifecycle and signed downloads remain.
- Purchase order line items, quantities, warehouse/inventory controls and detailed inspection/delivery state remain.
- Production TLS/reverse proxy, secrets, monitoring, penetration testing, end-to-end browser coverage and Windows service installer remain.
- Backup/restore helpers cover SQLite development only, not production disaster recovery.
- Docker image build is validated; Docker Compose runtime smoke test, Windows native execution and production deployment have not been performed here.

Do not use the current SQLite/development setup for confidential or live organizational data. Passing CI is not security certification or production sign-off.

## Immediate next engineering queue

1. Implement PostgreSQL with versioned Alembic migrations and tenant-safe RLS policies.
2. Add durable append-only audit events across all business mutations.
3. Add SSO/MFA integration seam and login throttling/session administration.
4. Complete order line items, quantities, goods inspection and warehouse receipt/return.
5. Implement secure document attachments and archive package integrity checks.
6. Add browser E2E, PostgreSQL integration, migration and security tests; validate Windows installer and recovery drills.
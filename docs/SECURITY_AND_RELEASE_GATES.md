# Security and release gates

## Current development status
This repository contains an initial FastAPI/SQLite development slice. It is not approved for production or sensitive organizational data.

## Mandatory before organizational pilot
1. Replace caller-supplied company and approver identifiers with authenticated server-side identity.
2. Implement RBAC and company/tenant authorization on every endpoint; never trust a request's company_id as authorization.
3. Move persistence to PostgreSQL, add reviewed migrations, tenant-safe constraints and PostgreSQL RLS policies.
4. Enforce approval separation of duties and role-to-stage permissions.
5. Add audit events that are append-only and include actor, tenant, entity, version, action, timestamp and correlation ID.
6. Add secure document/attachment storage, malware scanning, encryption at rest, key rotation and signed download controls.
7. Add CSRF/session controls for browser authentication, rate limiting, secret management, backup/restore drills and operational monitoring.
8. Execute full CI, integration, migration, security and browser E2E tests in a controlled environment.

## Workflow invariants
- Approval decisions are tied to a specific contract version.
- Approval order is legal, finance, then executive.
- A rejected contract returns to draft; a new version clears approval of the previous version.
- Archiving requires approval of the current version.
- The database blocks inserting a new version after archive.

## Known limitation
The current `approver_id` is supplied in the request and is not authenticated. Approval records therefore demonstrate workflow behavior only; they do not prove real authorization or valid human approval.

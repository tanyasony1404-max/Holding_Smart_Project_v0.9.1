# Candidate 139 — PostgreSQL approval-ledger insert identity guard

**Status:** implementation candidate; PostgreSQL exact-head CI and independent review pending.  
**Parent:** Candidate 138 / commit `46c102a1b9c41190e55de946bbc4ce315110a585`.

## Finding
The application-role default table privileges include `INSERT`. Migration 035 prevents approval-ledger UPDATE/DELETE but does not revoke INSERT. The tenant RLS policy constrains company scope, not the identity, role or stage order of a new approval row. Migration 041 checks the presence of three approved rows at the archive boundary, but does not validate how those rows were inserted.

## Change
Migration 042 installs a PostgreSQL `BEFORE INSERT` trigger owned by the non-login `holding_auth_lookup` role. It binds the ledger row to the signed current user/company context, derives the active user's email from `auth_users`, verifies that `approver_id` matches the authenticated identity, requires the current version in review, prevents creator/self and repeated-user approvals, enforces legal → finance → executive order, and checks the existing manager/senior_manager role policy.

The API route remains unchanged and continues to write its existing hash-chained audit event in the same transaction. SQLite remains the local-development adapter; its existing application checks and tests are unchanged.

## Regression coverage
A new PostgreSQL integration test uses the real `holding_app` connection with valid signed user/tenant context and proves rejection of a spoofed approver, finance-before-legal insertion, and manager-to-executive escalation, followed by a successful ordinary three-stage API sequence.

## Acceptance gates
- Exact-head CI: Linux/SQLite, PostgreSQL 16, authenticated Chromium E2E and Windows smoke all pass.
- Confirm trigger owner and minimal SELECT grants; verify no public execute path.
- Confirm API and database errors remain controlled and no audit-chain regression occurs.
- Independent security review and product-owner sign-off remain required; this candidate does not authorize GO-LIVE.

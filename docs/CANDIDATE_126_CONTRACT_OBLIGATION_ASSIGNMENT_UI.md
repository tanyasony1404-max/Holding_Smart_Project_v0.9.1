# Candidate 126 — contract-obligation assignee UI and browser verification

Date: 2026-12-22
Parent: Candidate 125 final checkpoint commit aa23761146f13a963e0c7d15431e9be424846b75
Branch: feature/candidate-126-contract-obligation-assignment-ui-2026-12-22

## Finding

The contracts module already had a tenant-scoped obligation assignment API and transactional idempotency, but the selected-contract obligations panel exposed creation/editing without a direct organization-member assignment control. Assignment existed in the data/API layer without an easy end-user workflow on the contract screen.

## Implementation

- Added a compact assignment panel within the selected contract's obligations area.
- Active open/in-progress obligations display a “تخصیص مسئول” action.
- Opening the action retrieves only active members of the selected company through the existing specialist-authorized assignee endpoint.
- The form shows only the member's display name, never email/session data; company, contract and obligation IDs are bound from the selected contract context.
- Saving uses the existing PUT /api/contracts/{contract_id}/obligations/{obligation_id}/assignee API with a stable per-company/contract/obligation/payload Idempotency-Key.
- The existing backend continues to enforce specialist role, company membership, active-member requirement, open-state check, append-only audit and transaction-scoped replay.
- The UI asks for an active member when submitting; the endpoint still supports null/unassign for API clients.

## Browser E2E added

The authenticated contract lifecycle now creates an obligation from the selected contract panel, verifies HTTP 201 and the creation idempotency header, opens the assignment panel, fetches the active company-member list, selects the existing manager account, submits the assignment, and verifies the returned assigned_user_id, idempotency header and updated UI state.

The scenario uses the isolated company fixture and does not rely on any live organizational member or data.

## Scope and safeguards

- No database schema, migration or new table.
- No new authorization semantics or backend bypass.
- No cross-company selector content; server-side company authorization remains authoritative.
- Closed/waived obligations do not expose the assignment action.
- No changes to the archive gate, contract approval ordering, procurement trace or signature evidence rules.

## Verification status

- Product/UI and E2E changes are in the Candidate 126 branch; exact-head CI is pending.
- Required gates: Linux/SQLite, PostgreSQL 16, Chromium authenticated browser E2E and Windows smoke.
- Parent Candidate 125 code/test commit 6931ba0c5bd2f7e6e75cf967b2a13d8dc3aa2c9b passed all four CI jobs in run #1331. Candidate 125 documentation-final commit d8b8d62ddbfca6591687887a14b6e5e2cbb9114c run #1332 is the parent finalization gate and must complete successfully before dependent PR merging.

## Acceptance criteria

- Specialist can open assignment for an open/in-progress obligation in the selected contract.
- The selector includes only active company members and no emails/session details.
- Assignment is saved with the existing idempotency key and receives HTTP 200.
- The selected contract's obligation list reflects that an assignee is assigned.
- Non-specialist and cross-company cases remain denied by the existing API; endpoint API/PostgreSQL scope tests remain required.
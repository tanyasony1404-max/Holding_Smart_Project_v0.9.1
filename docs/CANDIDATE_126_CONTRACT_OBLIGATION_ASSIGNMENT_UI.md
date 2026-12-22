# Candidate 126 — selected-contract entry to the existing obligation-assignment module

Date: 2026-12-22
Parent: Candidate 125 final checkpoint commit aa23761146f13a963e0c7d15431e9be424846b75
Branch: feature/candidate-126-contract-obligation-assignment-ui-2026-12-22

## Finding and correction

The project already has a shared assignment panel and personal work queue in `app/static/contract_assignments.js`. The missing usability link was a direct action in a selected contract's obligations table.

The first Candidate 126 attempt added a second static panel with the same DOM ID as the existing dynamically-created panel. Real-browser CI exposed the collision: the shared module skipped creation of its form and then attempted to register a listener on a missing element. The duplicate static panel and duplicate handlers were removed. The existing module is now the sole assignment UI and persistence path.

## Implemented

- Open/in-progress obligation rows in the selected contract show `تخصیص مسئول` and the current assignment state.
- Clicking the row action calls `window.openContractObligationAssignment(contract_id, obligation_id)` from the existing shared module.
- The shared module refreshes the current company's open obligations and active members, then preselects the exact contract/obligation in its existing panel.
- Assignment and unassignment both use the established endpoint and persistent Idempotency-Key implementation.
- After a successful write, the shared module refreshes the global list and the selected-contract obligations panel.
- The selected-contract refresh function is exposed for reuse by the shared assignment module.
- The existing personal work queue remains unchanged and is covered through an authenticated manager account.

## Browser verification

The authenticated Chromium contract lifecycle creates an obligation in the selected contract, opens the shared panel from that exact row, assigns the active same-company manager, verifies HTTP 200 and Idempotency-Key, and verifies the row shows `تخصیص دارد`. The manager then sees the obligation in the personal work queue. The specialist returns to the contract, clears the assignee, verifies the API returns `assigned_user_id: null`, and checks the row returns to `تخصیص نیافته`.

## Scope and safeguards

- Product/UI changes are in `app/static/app.js` and `app/static/contract_assignments.js`; browser E2E is in `tests/test_browser_e2e.py`.
- No new assignment panel, duplicate persistence logic, new table, schema migration or backend authorization change.
- Same-company active membership, specialist-role validation, assignment audit and transaction-scoped idempotency remain enforced by the existing API.
- Closed/waived obligations do not expose the assignment action.
- No archive gate, approval order, signature evidence, or procurement behavior changed.

## Verification status

- Earlier exact-head runs #1339/#1342 failed in Chromium because of the duplicate DOM ID. This is a genuine frontend integration defect that has been removed; it was not an API/authorization failure.
- Current final E2E commit: `20e21f03e15fead44ffa6b7e6facd76c27f86936` adds direct selected-contract assignment and unassignment assertions.
- A test context ordering correction is committed as `9f8d28763865ead0f873dc1c13c7c63f78ca3c4c`.
- Latest exact-head CI run #1355 / run ID `51160825012` targets commit `9f8d28763865ead0f873dc1c13c7c63f78ca3c4c`; it was queued when this report was updated. Do not mark accepted until Linux/SQLite, PostgreSQL 16, Chromium and Windows jobs all pass on this exact head.
- PR #141 remains Draft/Open and unmerged.

## Acceptance criteria

- A user can start assignment from the selected contract's obligation row without navigating to a duplicate form.
- The shared selector contains only active members of the selected company and exposes no email/session details.
- Assignment and unassignment use idempotency keys and return HTTP 200.
- Assignment appears in the assignee's personal work queue.
- The selected contract's obligation table refreshes to show assigned/unassigned state.
- All four CI jobs pass on the final branch commit.
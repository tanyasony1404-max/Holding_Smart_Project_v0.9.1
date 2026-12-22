# Candidate 126 — selected-contract entry to the existing obligation-assignment module

Date: 2026-12-22
Parent: Candidate 125 final checkpoint commit aa23761146f13a963e0c7d15431e9be424846b75
Branch: feature/candidate-126-contract-obligation-assignment-ui-2026-12-22

## Finding and correction

The project already had a shared assignment panel and personal work queue in `app/static/contract_assignments.js`. The gap was that a user viewing one contract's obligations had no direct action to open that shared panel with the selected obligation pre-filled.

The first Candidate 126 attempt introduced a second static panel using the same DOM ID as the dynamically-created panel. Browser CI showed that the existing module then skipped creation of its form, leading to null-element `addEventListener` errors in both the contracts and commercial E2E scenarios. The duplicate static panel was removed; Candidate 126 now reuses the existing panel. This avoids duplicate persistence and authorization code.

## Implemented

- Open/in-progress rows in the selected contract's obligations list show `تخصیص مسئول`.
- Selecting the action opens the existing shared assignment panel, loads the current company's active members and preselects the exact contract obligation.
- Assignment and unassignment both use the established endpoint and persistent Idempotency-Key implementation in `contract_assignments.js`.
- After a successful assignment or unassignment, the selected-contract obligation list is refreshed so the assignee state is visible in context.
- The shared panel continues to show display names only; same-company active-member validation and specialist authorization remain server-side.

## Browser verification

The authenticated Chromium contract lifecycle creates an obligation in the selected contract, invokes the shared assignment panel from that row, assigns the active same-company manager, checks HTTP 200 and Idempotency-Key, and verifies the row displays `تخصیص دارد`. It then selects `بدون مسئول`, verifies the null assignee result and key, and confirms the row changes back to `تخصیص نیافته`.

## Scope

- No schema, migration or new table.
- No backend authorization or API semantics changed.
- The existing global assignment panel is reused; no duplicate assignment form is retained in the contract page.
- Closed/waived obligations remain non-assignable through the existing API.

## Verification status

- The earlier CI browser failure on run #1339/#1342 was caused by the duplicate DOM ID; the logs showed the old assignment module failed to find its dynamically-created form.
- The DOM collision was removed; existing module was exported through a selected-contract entry function; the selected obligation details refresh after the shared panel submits.
- Latest exact-head CI run #1347 / ID 51160264733 was started on branch head 9f00e8647223ecc35fbc3b9e2d1dcc0c3d9d1133. The next commit adds the updated browser scenario and report; no PASS claim until four jobs conclude successfully.
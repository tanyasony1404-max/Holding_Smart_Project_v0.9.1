# Contract obligation assignment and personal inbox

Contract obligations can be assigned to an active user account that belongs to the same company as the contract. The assignment field is nullable so existing records and free-text responsibility labels remain compatible.

- The assignment directory returns only active members of the selected company and only their account ID and display name. It never returns email addresses or session data.
- Assignment and reassignment require an authenticated account with the `specialist` role or above. The directory and personal inbox never fall back to unauthenticated development mode.
- A database trigger independently checks same-company membership and active account status. While open/in-progress work is assigned, the last company membership cannot be removed and the account cannot be deactivated until the work is reassigned or unassigned.
- The personal inbox requires an authenticated account and lists only that user's open or in-progress obligations in the selected company. Completed and waived items are excluded.
- Assignment and unassignment are recorded in the existing append-only company audit trail.
- Unassigned legacy obligations remain visible in the company register. The separate `assigned_user_id` relation never overwrites or clears the legacy free-text `responsible_person` field, including when the account assignment is removed.
- No email, SMS, push message, or external notification is sent. `reminder_date` remains an in-app due indicator only.

The feature does not grant contract approval, purchasing, or archive permissions. Existing contract approval and archive controls remain unchanged.

Database change is delivered by `migrations/versions/023_contract_obligation_assignments.sql`; SQLite installations receive the equivalent additive column and validation triggers at startup.

## Database privilege minimization

Migration `031_restrict_obligation_lookup_privileges.sql` narrows the no-login `holding_auth_lookup` role's access to contractual obligations. Guard functions need only `company_id`, `assigned_user_id`, and `status` to prevent cross-company assignment and unsafe membership/account offboarding. The previous table-wide SELECT grant is revoked; these three columns are granted individually. PostgreSQL integration verifies that table-wide SELECT and `title` column access are denied.


## Transaction-scoped idempotency for obligation writes

The create, account-assignment/unassignment, and status-transition commands accept an optional `Idempotency-Key` header. The key is scoped by authenticated actor, company, operation, and a canonical request fingerprint containing the exact contract/obligation identifiers and payload.

- Obligation creation commits the obligation row, append-only audit event, and replay response in one database transaction. A lost-response retry returns the original HTTP 201 response.
- Assignment/unassignment commits the assignee change, audit event when the assignee actually changes, and HTTP 200 replay response together. An identical no-op assignment is also recorded as a completed idempotent operation but does not create an extra audit event.
- Status transitions commit the new status, resolution note, audit event, and HTTP 200 replay response together.
- Same key + same request replays the original response with `Idempotency-Replayed: true`, including when the obligation has since moved to another lifecycle state.
- Same key + different target, assignee, contract, obligation, or payload returns HTTP 409. It does not duplicate the business effect or audit event.
- Keys expire after the shared idempotency retention window of seven days. The browser keeps an unfinished key in per-tab `sessionStorage` and only clears it after a successful response.
- The API uses the existing migration 033 table and shared idempotency helper; no schema migration is required.

The optional key preserves compatibility with direct API clients that do not yet send it. Authentication, company membership, role thresholds, same-company assignee validation, and all existing status-transition rules remain enforced.

## Idempotent edits to an existing obligation

The `PATCH /api/contracts/{contract_id}/obligations/{obligation_id}` edit command also accepts an optional `Idempotency-Key`.

- The fingerprint is scoped to the authenticated actor, company, exact contract and obligation IDs, and the normalized partial-update payload.
- The edit, append-only audit event, and serialized HTTP 200 response are committed in the same database transaction.
- A retry with the same key and payload replays the original response with `Idempotency-Replayed: true`, even if the obligation has subsequently been completed or waived.
- Reusing the key with a different field value returns HTTP 409. It cannot apply a second payload under the original operation key.
- A no-op edit also records its completed response for reliable retries, but does not add a duplicate audit event.
- SQLite reserves the writer before reading lifecycle state; PostgreSQL uses transaction-scoped idempotency and the existing contract row lock.
- The edit workbench keeps the pending key per tab and per exact obligation/payload and clears it only after a successful response.

The feature uses migration 033 and the shared seven-day idempotency retention window. No migration or external notification behavior is introduced.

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

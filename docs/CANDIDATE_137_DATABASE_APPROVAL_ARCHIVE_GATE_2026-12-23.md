# Candidate 137 — Database-enforced approval-stage archive gate

## Defect confirmed
The API workflow records the three required approval stages (`legal`, `finance`, `executive`) in the append-only `contract_approvals` ledger and only then marks the current contract version approved. However, the existing archive database trigger checked only `status='approved'` and `approved_version=current_version`, plus signature evidence/reviews. It did not independently verify the three stage rows. A direct SQL caller could set those status columns without ledger evidence and then pass the database archive gate after adding accepted signature evidence.

## Changes
- Add `require_contract_approval_stages` to the API archive command. It reads the exact current-version decisions and returns HTTP 409 unless all three configured stages are present and approved.
- Extend archive readiness with per-stage status, `missing_approval_stages`, and blocker code `approval_stages_incomplete`.
- Add a SQLite trigger, independent of the API, that rejects archive-state changes unless exactly three current-version approval rows are approved. Stage values are constrained to the three configured stages and unique per version.
- Add PostgreSQL migration `041_contract_archive_all_approval_stages.sql` with an equivalent trigger that explicitly checks legal, finance and executive rows for the exact current version.
- Add a SQLite regression test that spoofs only status fields, creates valid signature evidence and independent acceptance, then proves both API and direct SQL archive attempts fail with no archive state change.
- Add PostgreSQL integration coverage for the same direct-SQL bypass scenario.
- Update PostgreSQL migration inventory expectations from 40 to 41.

## Preserved behavior
- The three stage order and approval workflow are unchanged.
- Approval decisions remain append-only; rejected or missing decisions do not satisfy the gate.
- Current-version approval, signature evidence and the latest independent acceptance of every signature remain separate mandatory gates.
- New contract versions require their own approval cycle.
- No historical approval records are fabricated, migrated or backfilled.
- Existing legacy archive rows are not rewritten.
- Successful archive still retains lifecycle status `approved` and sets only `archive_status='archived'`.

## Verification
Exact-head CI result is pending. Candidate137 remains Draft/Open/Unmerged and is stacked on Candidate136, not main.

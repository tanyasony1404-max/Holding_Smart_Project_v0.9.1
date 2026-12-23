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
Exact-head CI #1431 / run ID `51380021684` on commit `a95870e6eda589f3729099b8a6d9ab23497f58ec`: SUCCESS — all four jobs. Linux/SQLite: `327 passed, 59 skipped, 1 warning`; PostgreSQL16 integration including migration 041 and the direct-SQL approval-ledger bypass test; authenticated Chromium E2E; Windows SQLite, launcher, occupied-port auto-selection, API health, Portable build and out-of-checkout EXE smoke all PASS. The Windows Portable EXE selected port 55534 while port 8000 was occupied. Linux manifest verified 212 files.
[CI run](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51380021684).
Artifacts (GitHub-reported ZIP SHA-256; not independently downloaded/rehashed): source bundle `17683232163` (712,735 bytes; `8e8590f94e6ca0283b6ada3e0d826e60ee46dc488f7297250e59bdf0c78edf2b`); manifest `17683705592` (10,951 bytes; `7cedd94bf1d265d62ca3be8988b9d6f3d86888706610b8298888762907ddc64a`); Windows Portable `17682062909` (44,494,460 bytes; `88d62810eda4c7959fcbf0ed2d653b4e747716cec389060b66192fb4a653bf13`). Internal Windows Portable ZIP SHA-256 before GitHub artifact wrapping: `92190f6c361fb4e8a67911649f8c4166f81eabc0a66c20ade057f2325d094a9a`.
Candidate137 PR #152 remains Draft/Open/Unmerged and is stacked on Candidate136, not main.

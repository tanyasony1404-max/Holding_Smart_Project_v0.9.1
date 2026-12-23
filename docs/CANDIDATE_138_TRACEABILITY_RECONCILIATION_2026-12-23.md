# Candidate 138 — Traceability reconciliation for Candidates 134, 136 and 137

## Purpose
Reconcile the machine-readable source/CI ledger with the confirmed exact-head CI evidence and Candidate/PR history that had been present in Dropbox checkpoints but not fully represented in the registry.

## Newly added candidate/PR history
- Candidate134 / PR #149, exact head `89cd2f492f94e604e228ab7932e752e60d7e69cb`, CI #1405 SUCCESS.
- Candidate136 / PR #151, exact head `91a6af41f1df226e5a7416dc5642c517fd9e0262`, CI #1417 SUCCESS.
- Candidate137 / PR #152, exact head `a95870e6eda589f3729099b8a6d9ab23497f58ec`, CI #1431 SUCCESS.

## Candidate137 archive security defect and fix
The old archive trigger checked approved status/version and signed evidence but did not independently verify approved legal, finance and executive ledger rows. A direct SQL bypass was reproduced. Candidate137 adds API readiness/transition checks, SQLite trigger and PostgreSQL migration 041; regression tests prove both API and direct SQL attempts are rejected without the three current-version approvals.

## Candidate137 CI #1431
All four jobs SUCCESS:
- Linux/SQLite: 327 passed, 59 skipped, 1 warning.
- PostgreSQL16 integration including migration 041 and direct-SQL bypass regression.
- Authenticated Chromium browser E2E.
- Windows SQLite, auto-port launcher while 8000 was occupied, local API health, Portable EXE build and out-of-checkout EXE smoke.
- Source manifest verified 212 files.
Artifacts: source bundle `17683232163`; manifest `17683705592`; Windows Portable `17682062909`. GitHub-reported artifact ZIP SHA-256 digests are recorded in Candidate137's implementation note; the raw Windows Portable ZIP digest from the Windows runner is also recorded. No independent post-download hash verification was performed.

## Updated ledger totals
12 source documents, 27 framework sections, 15 master requirements, 9 grouped UAT scenarios, 10 Candidate/PR records, 7 exact CI evidence records, 10 R220 decisions, 7 project owner decisions, 3 unresolved history sources.

## Integrity boundaries
History ZIP remains not fully content-extracted/line-by-line audited. Standalone MASTER PROMPT 2.0 and MASTER COMMAND remain separate unresolved references. Candidate134–137 PRs remain Draft/Open/Unmerged; main unchanged. GO-LIVE remains NO-GO; project-wide weighted completion remains unavailable without an approved WBS.

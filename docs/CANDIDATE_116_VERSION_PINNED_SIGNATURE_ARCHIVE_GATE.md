# Candidate 116 — version-pinned signature evidence and archive readiness

Date: 2026-12-17  
Project: `Holding_Smart_Project_v0.9.1`  
Base: Candidate 115 / `3f08e5b1c41abb70b6b085063e698c0065b2e36c`  
Branch: `feature/candidate-116-version-pinned-signature-archive-2026-12-17`

## Finding

Creating a new contract version resets its lifecycle to draft, clears the approved version and increments the current version. Server-side gates already bind signature evidence and archival eligibility to the currently approved version. The dashboard, however, refreshed only the contract and version lists after version creation. Documents, signatures and archive readiness could remain displayed from the prior version until a later refresh. This was a stale-display/usability defect, not a demonstrated server-side archive bypass.

## Implementation

- Synchronize company and contract IDs across workflow, document and signature forms after version creation.
- Refresh the contract register, version history, document register, signature register and archive-readiness panel together.
- Add SQLite/API regression coverage for v1 approval, signed-copy evidence and independent review; v2 creation; stale evidence/review rejection; v2 re-approval and re-signing; and archive success only for v2.
- Add PostgreSQL 16 integration coverage for the same lifecycle, including a direct SQL assertion that the database archive constraint rejects the draft v2 state.
- Add a Node dashboard regression for form-context synchronization and refresh of all version-bound panels.

No schema migration or backend behavior change is included. Existing server/database archive gates remain authoritative.

## Local verification

- `tests/test_contract_signatures.py`, `tests/test_contracts.py`, `tests/test_workflow.py`, `tests/test_dashboard.py`: 72 passed.
- `python -m compileall -q app migrations tests`: passed.
- `node --check app/static/app.js` and `node --check app/static/contract_assignments.js`: passed.
- PostgreSQL execution was unavailable locally because `psycopg` is not installed. Full test collection failed for the same missing dependency; a broader non-PostgreSQL run exceeded the local time limit and is not counted as passed.

## CI and release boundary

The branch was created from the verified Candidate 115 head and contains the Candidate 116 implementation and tests. GitHub Actions must still execute Linux/SQLite, PostgreSQL 16, Windows and Chromium browser E2E jobs. Review any failures before accepting the candidate. A Draft PR does not imply merge or release approval.

Production Go-Live remains blocked on independent security review, organizational UAT, 500+ user / 20+ company load and soak testing, verified backup/restore/DR, monitoring and operational readiness.

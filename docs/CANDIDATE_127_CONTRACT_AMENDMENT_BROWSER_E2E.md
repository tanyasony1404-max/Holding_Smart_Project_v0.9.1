# Candidate 127 — browser E2E for contract amendment workbench

Date: 2026-12-23
Project: Holding_Smart_Project_v0.9.1
Parent: Candidate 126 — `feature/candidate-126-contract-obligation-assignment-ui-2026-12-22`
Branch: `feature/candidate-127-contract-amendment-browser-e2e-2026-12-23`
Code change: test-only; the existing amendment API and workbench implementation are reused without changing business behavior.

## Finding

The repository already had server/API, persistence, immutability, tenant-boundary and idempotency tests for contract amendments. The existing authenticated Chromium lifecycle test exercised templates, contract versioning, obligation assignment, approvals, signed evidence review and the archive gate, but did not exercise the amendment workbench through the rendered user interface.

That left an important gap between the implemented amendment feature and evidence that a user can create and inspect an amendment from an approved contract in the browser.

## Change

Extended `tests/test_browser_e2e.py` in the existing authenticated end-to-end contract lifecycle. After the parent contract reaches approval on current version 2, the browser test now:

- Opens the amendment workbench from the approved parent contract row.
- Confirms the baseline text is prefilled from the exact approved parent version.
- Selects a published company template and enters a separate amendment number, type, reason, change summary and proposed text.
- Creates the amendment through the visible form and verifies HTTP 201 plus an `Idempotency-Key`.
- Verifies parent contract ID, parent version 2, sequential amendment number, child contract number, draft/active child lifecycle and a 64-character parent-version SHA-256.
- Verifies the returned before/after snapshots match the displayed values.
- Verifies the child lineage panel and the read-only before/after diff.
- Verifies the parent remains approved on version 2 while the child is a separate draft on version 1.
- Continues the existing parent signed-evidence, independent-review and archive workflow afterward.

No production Python, JavaScript, schema, migration, API authorization, approval or archive behavior was changed.

## Local verification

- `python -m pytest -q tests/test_contract_amendments.py tests/test_contract_signatures.py tests/test_contracts.py`: **45 passed**.
- `python -m py_compile tests/test_browser_e2e.py`: passed.
- `python -m compileall -q app migrations tests`: passed.
- `node --check app/static/app.js` and `node --check app/static/contract_assignments.js`: passed.
- Local Chromium execution was attempted but could not start because the Playwright Chromium executable is not installed in this runtime. This is an environment limitation; the browser test has not been locally counted as passed.
- The full local test collector could not import eight PostgreSQL test modules because `psycopg` is absent. A non-PostgreSQL aggregate attempt exceeded the 120-second local command limit and is not counted as passed.

## Acceptance gate

Candidate 127 is not accepted until exact-head GitHub Actions completes the Linux/SQLite, PostgreSQL 16, authenticated Chromium and Windows jobs successfully. Review remains required. This test-only candidate is not a production or Go-Live authorization.

## Release boundary

The current portable delivery remains a single-user Windows/SQLite/loopback test package. The broader organization deployment gates documented in the project checkpoint remain open, including independent security review, SSO/MFA, external immutable audit retention, backup/restore/DR rehearsal, 20+ company and 500+ user load/soak tests, operational runbooks and owner UAT.

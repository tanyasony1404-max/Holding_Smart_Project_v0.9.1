# Candidate 128 — Amendment child approval, signature review and archive-gate browser E2E

**Project:** Holding Smart v0.9.1  
**Date:** 2026-12-23  
**Candidate branch:** `feature/candidate-128-amendment-child-archive-gates-e2e-2026-12-23`  
**Parent:** Candidate 127 exact head `5ef217be0d496da35fb88f2e0c6bb362043bd455`  
**Status at local authoring:** IMPLEMENTED LOCALLY / EXACT-HEAD CI PENDING / NOT MERGED  
**Release:** `GO-LIVE=NO-GO`

## 1. Purpose and gap

Candidate 127 proved that the amendment workbench creates a distinct child contract from the exact approved parent version and preserves the parent snapshot. The remaining user-journey gap was the full lifecycle of that independent child record. The child must not inherit the parent's approval or signature evidence, and it must not be archived before its own approval and signature-review gates are complete.

## 2. Change delivered

Extended `tests/test_browser_e2e.py` to exercise the amendment child through the authenticated rendered application:

1. Query archive readiness while the child is a draft and assert `contract_not_approved` and `signature_evidence_missing`; the archive action remains hidden and disabled.
2. Submit the child for review as its author.
3. Approve the exact child version in the enforced order: legal manager, finance manager, then executive senior manager, using distinct authenticated accounts.
4. Query readiness again and assert that approval alone is insufficient because signed-copy evidence is still missing.
5. Upload a signed-copy image to the child dossier and record signature evidence for the approved child version.
6. Assert the child remains blocked while the evidence review is pending (`signature_review_pending`).
7. Accept the evidence through a different senior manager, verify `ready=true` and `accepted_count=1`, and archive the child through the UI.
8. Re-query the parent and assert its lifecycle remains `approved`, `archive_status` remains `active`, and `current_version` remains 2 after the child is archived.
9. Continue the existing parent signed-evidence, independent-review and archive journey to retain regression coverage for the parent record.

The readiness assertions consume the server's actual JSON response and blocker codes; they do not infer readiness only from rendered labels.

## 3. Scope boundary

This candidate changes browser regression coverage and this report only. It does **not** change runtime code, API contracts, authorization rules, database schema, migrations, approval policy, legal requiredness, or archival policy. The existing server-side workflow and database guards remain the enforcement points. No organization-specific legal policy is assumed or fabricated.

## 4. Local validation

| Check | Result | Notes |
| --- | --- | --- |
| `python -m py_compile tests/test_browser_e2e.py` | PASS | Test source compiles. |
| `python -m compileall -q app migrations tests` | PASS | Python source compiles. |
| `node --check app/static/app.js` | PASS | No JavaScript syntax error. |
| `node --check app/static/contract_assignments.js` | PASS | No JavaScript syntax error. |
| `pytest -q tests/test_contract_amendments.py tests/test_contract_signatures.py tests/test_contracts.py` | PASS — 45 tests | Focused contract/amendment/signature regression. |
| `pytest -q tests/test_browser_e2e.py` | SKIPPED | Browser E2E is opt-in and the local environment does not have the configured Chromium runtime. This is not a browser PASS. |

## 5. Acceptance gates still required

- Exact-head GitHub Actions: Linux/SQLite pytest, PostgreSQL 16 integration, authenticated Chromium browser E2E, and Windows smoke.
- If a CI job fails, repair from its exact log and rerun against the new exact head; do not mark the candidate accepted based on a parent run.
- Keep the PR Draft/open and stacked on Candidate 127 until its parent chain and review are accepted. Do not merge this candidate or its parents as part of this continuation.
- After CI is green, publish source bundle, source manifest and portable artifact with SHA-256 verification; refresh the project checkpoint and read it back.

## 6. Release and compliance status

A successful candidate CI run would evidence this scoped browser journey only. It does not establish ISO certification, complete control-by-control applicability, independent security assessment, SSO/MFA, external immutable/WORM audit retention, backup/restore/DR rehearsal, production monitoring/runbooks, 20+ company / 500+ user load and soak capacity, UAT, owner policy approval, or production deployment. `GO-LIVE=NO-GO` remains unchanged.

**Overall project progress:** not computed. A current approved WBS and weighting model are not available in the evidence; the older November 2026 percentage is historical and is not reused as a current measure.

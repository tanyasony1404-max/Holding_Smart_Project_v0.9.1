# Candidate 129 — Manager-controlled contract-obligation waiver

**Project:** Holding Smart v0.9.1  
**Date:** 2026-12-23  
**Parent exact head:** Candidate 128 `14c135080cb3a405e509f8bc1ad75c941fba2145`  
**Branch:** `feature/candidate-129-manager-controlled-obligation-waiver-2026-12-23`  
**Status:** IMPLEMENTED / EXACT-HEAD CI PENDING / NOT MERGED  
**Release:** `GO-LIVE=NO-GO`

## 1. Verified gap

The obligation API already supports the terminal `waived` state, requires the `manager` role for that transition, requires a non-empty resolution note, writes an append-only audit event, stores the idempotent response, and marks the due state `resolved`. The contract-obligation register UI exposed only start and complete actions. A manager therefore had no supported user-interface action for an existing server capability.

This candidate closes that user-flow gap without inventing a new business rule.

## 2. Implementation

- Added a manager/senior-manager gate using the active selected-company membership already loaded by the dashboard.
- Exposed `صرف‌نظر از تعهد` only for open/in-progress obligations and only to a manager or senior manager.
- Kept the server-side `authorize_company(..., "manager")` check authoritative. The UI gate is not treated as a security boundary.
- Required the manager to enter a decision reason before sending the waiver command; an empty/cancelled prompt produces no write.
- Reused the existing transition API, persistent per-tab Idempotency-Key helper, append-only audit trail and terminal-state handling.
- Refreshes the register and selected-contract obligation table through the existing post-transition path.
- After waiver, the item appears as `صرف‌نظرشده` / `مختومه`, has `due_state=resolved`, and exposes no further lifecycle transition.

## 3. Automated regression coverage

Added API coverage for:
- specialist role receives HTTP 403 even with a supplied reason;
- manager cannot close the item with an empty reason (HTTP 422);
- manager waiver succeeds and records the reason and resolved timestamp;
- same key/request replays the exact result; changed payload under the same key conflicts (HTTP 409);
- a waived obligation cannot be reopened;
- the company register returns the waived terminal record;
- exactly one status-change audit event is recorded.

Extended authenticated real-Chromium E2E coverage to prove:
- the specialist sees no waiver action;
- the manager sees the waiver action for the same company obligation;
- the decision-reason prompt is mandatory;
- the UI sends the idempotency key to the existing API;
- the record subsequently appears in the waived filter with a terminal state and no further transition action.

## 4. Scope boundary

Changed files are limited to `app/static/app.js`, `tests/test_contracts.py`, `tests/test_browser_e2e.py`, and this report. No backend policy, API schema, database table, migration, approval chain, legal requiredness rule, reminder delivery channel, or archive behavior is changed.

The waiver is not contract approval, contract cancellation, document deletion, or archive permission. The existing obligation is retained as auditable history.

## 5. Standards and control traceability

The change supports least privilege / role-based access, company-context authorization, reason capture, append-only audit, retry safety, and controlled lifecycle state. It is traceable to the project's ISO/IEC 27001/27002 security-control baseline, ISO/IEC 25010 functional suitability/security, ISO/IEC/IEEE 12207 verification, and OWASP ASVS authorization/audit guidance. This scoped change is not an ISO certification or full control assessment.

## 6. Acceptance gates

- Exact-head GitHub Actions must pass on one immutable commit: Linux/SQLite tests, PostgreSQL 16 integration, authenticated Chromium browser E2E and Windows smoke.
- Inspect exact CI logs and repair any failure on a new head; parent run results are not substitutes for this candidate's exact-head acceptance.
- Review the stacked parent chain (Candidate 128 / PR #143 and earlier ancestors) before any merge. This candidate must remain unmerged until the chain is reviewed.
- After exact-head CI passes, verify Source Bundle, Source Manifest and Windows Portable integrity, then record hashes and Dropbox read-back evidence in the project checkpoint.

## 7. Release boundary

`GO-LIVE=NO-GO` remains. Independent security assessment, SSO/MFA, externally protected immutable audit, backup/restore/DR rehearsal, monitoring/runbooks, 20+ company / 500+ user load/soak, owner approvals, UAT, and production deployment remain separate release gates.

**Whole-project weighted progress:** not calculated because a current approved WBS and weighting denominator are not evidenced. Candidate completion must not be presented as whole-project completion.

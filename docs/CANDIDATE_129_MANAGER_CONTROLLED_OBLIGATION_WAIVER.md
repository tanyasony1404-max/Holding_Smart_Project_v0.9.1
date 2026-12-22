# Candidate 129 — Manager-controlled contract-obligation waiver

**Project:** Holding Smart v0.9.1  
**Date:** 2026-12-23  
**Parent exact head:** Candidate 128 `14c135080cb3a405e509f8bc1ad75c941fba2145`  
**Branch:** `feature/candidate-129-manager-controlled-obligation-waiver-2026-12-23`  
**Status:** IMPLEMENTED / EXACT-HEAD CI PASS / NOT MERGED  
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

- Exact-head code/test CI completed PASS on commit 80ce7d5cae7d005670d1e4d81212cfb4732ad6c2 in run #1375: Linux/SQLite, PostgreSQL 16, authenticated Chromium and Windows smoke all succeeded.
- Source Bundle, Source Manifest and Windows Portable from that exact run were downloaded and integrity-checked; 194/194 source hashes and 1,512/1,512 Portable checksums matched.
- The final report-only branch head contains the acceptance receipt; any further source or test change requires a new exact-head acceptance run.
- Review the stacked parent chain (Candidate 128 / PR #143 and earlier ancestors) before any merge. This candidate must remain unmerged until the chain is reviewed.

## 7. Release boundary

`GO-LIVE=NO-GO` remains. Independent security assessment, SSO/MFA, externally protected immutable audit, backup/restore/DR rehearsal, monitoring/runbooks, 20+ company / 500+ user load/soak, owner approvals, UAT, and production deployment remain separate release gates.

**Whole-project weighted progress:** not calculated because a current approved WBS and weighting denominator are not evidenced. Candidate completion must not be presented as whole-project completion.


## 8. Exact-head acceptance — PASS

- Exact tested commit: 80ce7d5cae7d005670d1e4d81212cfb4732ad6c2.
- GitHub Actions run #1375 / ID 51179194121: completed success; all four required jobs passed on this exact head:
  - test — Linux/SQLite application suite and Docker/PostgreSQL runtime smoke.
  - postgres-integration — PostgreSQL 16 integration suite.
  - browser-e2e — authenticated real Chromium contract lifecycle including manager-only waiver.
  - windows-smoke — Windows SQLite tests, launcher/API check, self-contained Portable build and Portable EXE smoke outside the source checkout.
- CI: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51179194121

## 9. Exact-run artifacts and integrity

Artifact IDs:
- Windows Portable: 17598481712.
- Source Bundle: 17598571261.
- Source Manifest: 17598446517.

Downloaded and verified ZIP SHA-256:
- Windows Portable outer CI artifact: 023e32502ed7329a19e85aa96393e1e7aae63270ee57cf7ac851b3415629eada.
- Source Bundle outer CI artifact: 79ae97c385dd85be765e9900c39422913a773771b54f0ec72d32989d183fdc1e.
- Source Manifest outer CI artifact: 2e55221f19185ea6d1e542bb20f0f98bdcc1581bb72d787fa7d6ad5a387812e1.

Integrity checks:
- All three outer ZIPs: CRC PASS.
- Source inner ZIP: 207 entries, CRC PASS; source Manifest: 194/194 hashes matched, missing=0, mismatch=0.
- Portable inner ZIP: 1,518 entries, CRC PASS; embedded SHA256SUMS: 1,512/1,512 hashes matched, missing=0, mismatch=0.

## 10. Scoped completion

Candidate 129 is accepted for the manager-controlled obligation-waiver UI and regression scope. The acceptance proves the new route through the current authenticated company-scoped UI and the existing server-side role, audit, idempotency and terminal-state controls. It does not mark the full contracts/commercial modules or whole project complete.

PR #144 remains Draft/Open and unmerged, stacked on Candidate 128. No production release or merge to main is implied. GO-LIVE=NO-GO remains unchanged.

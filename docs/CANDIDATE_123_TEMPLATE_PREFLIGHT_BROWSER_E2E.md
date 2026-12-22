# Candidate 123 — browser E2E for contract-template preflight

Date: 2026-12-22  
Parent: Candidate 122 exact head `8b1373451442a88a6ea5116286f2a917fe454e76`  
Branch: `feature/candidate-123-template-preflight-browser-e2e-2026-12-22`

## Purpose

Close a verification gap without duplicating product logic: Candidate 122 already implements the server-side template-placeholder preflight, Persian acknowledgement, specialist/company authorization, and contract-version pinning. Candidate 123 extends the existing real-Chromium contract lifecycle test so those behaviours are exercised through the actual rendered UI.

## Test change

The existing browser lifecycle fixture now publishes a template containing known placeholders for contract number, counterparty name, start date, and notes. The contract flow fills the first two fields and intentionally leaves `start_date` and `notes` empty. After the draft metadata is advanced to version 2, the test:

1. populates the existing document-generation form with the exact company and contract;
2. invokes the Word-generation button in Chromium;
3. captures and acknowledges the browser confirmation dialog;
4. asserts that the warning names the empty Persian labels `تاریخ شروع` and `یادداشت‌ها` and explicitly says requiredness policy is not configured;
5. captures the actual `POST .../documents/generate-docx` response, requires HTTP 201 and verifies `expected_current_version=2` was sent;
6. verifies the UI reports successful Word draft generation.

The existing lifecycle test continues after this step and still exercises submission, staged approvals, signature evidence and archive readiness.

## Safety and scope boundaries

- Test-only change: no product API, schema, migration, business transition, or runtime authorization rule is changed.
- No mandatory/optional field policy is invented. Empty known fields remain an advisory warning until a versioned Legal/Business policy is approved for each template family.
- Unsupported and malformed placeholders remain blocked by the Candidate 122 server-side contract.
- No new identifiers, KPI, external integration, or certification claim is introduced.

## Verification status

- Browser test update commit: `307f83e557ad07bd1de4d4ae21df001eb1f8c3fb`; selector correction commit: recorded in the branch history.
- Local syntax compilation of the modified test was successful before the remote branch update.
- First CI run #1312 exposed a follow-on test-selector regression after the new Word draft was correctly generated: the older signed-evidence selector assumed a single document and became ambiguous when the draft DOCX and signed PNG both existed. The new preflight assertions had already passed. The selector was scoped to the exact signed PNG filename; exact-head run #1315 then passed all four CI jobs.
- Production / GO-LIVE: NO-GO. This test does not close independent security, SSO/MFA, external immutable audit, backup/DR, 20+ company / 500+ user load/soak, monitoring, owner approval, or business UAT gates.

## Acceptance criteria

- The browser presents the warning when known placeholders are empty.
- The user can acknowledge the warning and continue without an invented requiredness policy.
- The generation request is pinned to the same contract version returned by preflight.
- The Word draft is created successfully and the UI displays its result.
- Existing contract governance and archive gate assertions continue to pass.

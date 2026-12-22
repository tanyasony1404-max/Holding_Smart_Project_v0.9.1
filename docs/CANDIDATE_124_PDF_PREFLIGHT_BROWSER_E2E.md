# Candidate 124 — PDF template-preflight browser verification

Date: 2026-12-22  
Parent: Candidate 123 exact head `6343ef05994e8d8312dcfd8ee2b8d9d2cd635b71`  
Branch: `feature/candidate-124-pdf-preflight-browser-e2e-2026-12-22`

## Purpose

Candidate 122 added the shared placeholder preflight to both DOCX and PDF generation. Candidate 123 verified the DOCX path through the real Chromium UI. Candidate 124 closes the corresponding browser-coverage gap for PDF and proves that a user declining the advisory warning produces no PDF write request.

## Browser scenario added

The existing authenticated contract lifecycle test now:

1. retains the same contract at version 2 and a template with known-but-empty `start_date` and `notes`;
2. clicks the PDF action and captures the actual Persian browser confirmation;
3. dismisses the confirmation and asserts that no `POST .../documents/generate-pdf` request was sent;
4. clicks PDF again, accepts the warning, and captures the real PDF generation response;
5. asserts HTTP 201, the exact `expected_current_version=2` query parameter and the UI's PDF success message;
6. continues through the existing submission, independent approval stages, signature evidence and archive-readiness journey.

## Scope and safeguards

- Test-only; no product API, schema, migration, business transition, or authorization behavior changes.
- The same shared preflight remains authoritative for DOCX and PDF; this candidate does not duplicate product rules.
- Empty known placeholders stay advisory until a versioned per-template Legal/Business requiredness policy is approved.
- Dismissing the warning is expected to stop the action before any PDF write request.
- No new KPI, identifier, external integration, or certification claim.

## Verification status

- Code/test commit: `b6bd41f11b63e3ebb142db9c564978f627fbb963`.
- Parent Candidate 123 exact-head CI #1316 / run ID `51152095133` passed all four jobs: Linux/SQLite, PostgreSQL 16, Chromium E2E and Windows smoke.
- Candidate 124 exact-head CI: pending. Do not treat the parent run as Candidate 124 test evidence.
- Production / GO-LIVE remains NO-GO pending independent security assessment, SSO/MFA, externally protected immutable audit, backup/DR, monitoring/runbooks, 20+ company / 500+ user load/soak, owner decisions and UAT.

## Acceptance criteria

- The PDF action presents the same warning as DOCX when known placeholders are empty.
- Dismissing the warning sends no PDF generation request and persists no PDF.
- Accepting the warning sends PDF generation pinned to the exact preflight contract version.
- PDF creation returns HTTP 201 and the UI displays its success result.
- The full contract lifecycle and archive-gate browser assertions continue to pass.

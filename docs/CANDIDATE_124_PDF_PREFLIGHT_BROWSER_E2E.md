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

- Initial exact-head browser run exposed a test synchronization defect: the test asserted immediately after clicking, before the asynchronous preflight GET response had returned. The UI had no assertion showing a product write defect. The test now waits for the real preflight response, validates `empty_fields`, and then validates the warning/cancel or accepted PDF path.
- Test commits: initial PDF scenario `b6bd41f11b63e3ebb142db9c564978f627fbb963`; explicit preflight-response capture `91f83237bc8f49e7722efdd6dccaa1994402d688`; response-synchronized assertions `975ab0a7097d9c5a383557d46d1dbc1844413ba0`.
- Parent Candidate 123 exact-head CI #1316 / run ID `51152095133` passed all four jobs: Linux/SQLite, PostgreSQL 16, Chromium E2E and Windows smoke.
- Exact-head CI #1324 / run ID `51154912430` on final head `6a109799c7b1b5a2819c6179a57f16d21835322c` completed successfully in all four jobs: Linux/SQLite, PostgreSQL 16, Chromium browser E2E and Windows smoke.
- Production / GO-LIVE remains NO-GO pending independent security assessment, SSO/MFA, externally protected immutable audit, backup/DR, monitoring/runbooks, 20+ company / 500+ user load/soak, owner decisions and UAT.

## Acceptance criteria

- The PDF action presents the same warning as DOCX when known placeholders are empty.
- Dismissing the warning sends no PDF generation request and persists no PDF.
- Accepting the warning sends PDF generation pinned to the exact preflight contract version.
- PDF creation returns HTTP 201 and the UI displays its success result.
- The full contract lifecycle and archive-gate browser assertions continue to pass.

## CI artifact inventory — run #1324

- Windows Portable artifact ID: `17589200291` (45,? bytes as reported by GitHub).
- Source Bundle artifact ID: `17588073812`.
- Source Manifest artifact ID: `17587729573`.
- Downloaded and rechecked: source manifest 189/189, Windows Portable checksum inventory 1,512/1,512, outer and nested ZIP CRCs PASS.
- Local consolidated delivery archive: `HoldingSmart_Candidate124_Local_Test_Delivery_2026-12-22.zip`, SHA-256 `5fecf24c19b8cc368c75f65061384d917315bc549d35bcd6a5f98c1b12ad4c2a`.
- Product/runtime remains local Windows Portable, SQLite and loopback; production GO-LIVE remains NO-GO.

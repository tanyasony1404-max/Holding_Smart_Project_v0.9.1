# Candidate 126 — selected-contract entry to the existing obligation-assignment module

Date: 2026-12-22
Parent: Candidate 125 final checkpoint commit aa23761146f13a963e0c7d15431e9be424846b75
Branch: feature/candidate-126-contract-obligation-assignment-ui-2026-12-22

## Finding and correction

The project already has a shared assignment panel and personal work queue in `app/static/contract_assignments.js`. The missing usability link was a direct action in a selected contract's obligations table.

The first Candidate 126 attempt added a second static panel with the same DOM ID as the existing dynamically-created panel. Real-browser CI exposed the collision: the shared module skipped creation of its form and then attempted to register a listener on a missing element. The duplicate static panel and duplicate handlers were removed. The existing module is now the sole assignment UI and persistence path.

## Implemented

- Open/in-progress obligation rows in the selected contract show `تخصیص مسئول` and the current assignment state.
- Clicking the row action calls `window.openContractObligationAssignment(contract_id, obligation_id)` from the existing shared module.
- The shared module refreshes the current company's open obligations and active members, then preselects the exact contract/obligation in its existing panel.
- Assignment and unassignment both use the established endpoint and persistent Idempotency-Key implementation.
- After a successful write, the shared module refreshes the global list and the selected-contract obligations panel.
- The selected-contract refresh function is exposed for reuse by the shared assignment module.
- The existing personal work queue remains unchanged and is covered through an authenticated manager account.

## Browser verification

The authenticated Chromium contract lifecycle creates an obligation in the selected contract, opens the shared panel from that exact row, assigns the active same-company manager, verifies HTTP 200 and Idempotency-Key, and verifies the row shows `تخصیص دارد`. The manager then sees the obligation in the personal work queue. The specialist returns to the contract, clears the assignee, verifies the API returns `assigned_user_id: null`, and checks the row returns to `تخصیص نیافته`.

## Scope and safeguards

- Product/UI changes are in `app/static/app.js` and `app/static/contract_assignments.js`; browser E2E is in `tests/test_browser_e2e.py`.
- No new assignment panel, duplicate persistence logic, new table, schema migration or backend authorization change.
- Same-company active membership, specialist-role validation, assignment audit and transaction-scoped idempotency remain enforced by the existing API.
- Closed/waived obligations do not expose the assignment action.
- No archive gate, approval order, signature evidence, or procurement behavior changed.

## Exact-head verification — PASS

- Final product/code/test head tested: `9af4550d0c02326a352a857e6db0bd0a35c6e28a`.
- GitHub Actions run #1357 / ID `51160982679`: **completed / success**, with all four jobs green: Linux/SQLite pytest, PostgreSQL 16 integration, authenticated Chromium browser E2E, and Windows smoke. Docker/PostgreSQL runtime smoke and `node --check` for `app.js` and `contract_assignments.js` also passed.
- PR #141 remains Draft/Open and unmerged; the exact tested branch head is unchanged by the docs-only follow-up commits.

## Artifact integrity and delivery

- Windows Portable artifact ID: `17591150888`; source bundle: `17590273385`; source manifest: `17590604508`.
- Source ZIP: 204 entries, CRC PASS. Manifest: 191/191 hashes matched, missing=0, mismatch=0.
- Windows Portable ZIP: 1,518 entries, CRC PASS. Embedded SHA256SUMS: 1,512/1,512 files matched, missing=0, mismatch=0.
- Local consolidated package: `HoldingSmart_Candidate126_Local_Test_Delivery_2026-12-22.zip`; 45,158,591 bytes; SHA-256 `132b705f1c8ae6eeb1148860164b757802101e29473c55749bc29c305b4985af`; outer ZIP CRC PASS.
- Dropbox contains the exact run #1357 components at `/Holding_Smart_Project_v0.9.1/05_Final_Handover/`: `HoldingSmart_Candidate126_Windows_Portable_CI1357.zip` (44,512,880 bytes), `HoldingSmart_Candidate126_Source_Bundle_CI1357.zip` (648,156 bytes), and `HoldingSmart_Candidate126_Source_Manifest_CI1357.zip` (9,801 bytes).
- Canonical Dropbox package copy is `HoldingSmart_Candidate126_Local_Test_Delivery_2026-12-22_Revalidated.zip` (45,158,591 bytes; file ID `id:dGNhxE6zp50AAAAAAAAGZg`). Dropbox metadata confirms the exact size. An earlier initial upload using the unsuffixed filename reports 45,150,767 bytes; do not treat that initial snapshot as the byte-identical local ZIP or assign it the local SHA above.

## Release boundary

- The Windows Portable is for single-user Windows / SQLite / loopback local testing only. PostgreSQL was tested in CI/Compose; it has not been deployed to the organization's multi-company environment.
- PR #141 remains Draft/Open and not merged. Production / GO-LIVE remains NO-GO pending source-admission/owner approval, independent security assessment, SSO/MFA, externally protected immutable audit, backup/DR, 20+ company / 500+ user load/soak, monitoring, owner decisions and UAT.
- Candidate 126 branch-level verification is complete (4/4 CI jobs and artifact integrity); whole-project weighted progress is not asserted without an approved WBS, weights and acceptance denominator.
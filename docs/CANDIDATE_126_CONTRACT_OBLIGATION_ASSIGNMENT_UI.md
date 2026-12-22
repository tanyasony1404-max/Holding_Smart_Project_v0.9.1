# Candidate 126 — selected-contract entry to the existing obligation-assignment module

Date: 2026-12-22
Parent: Candidate 125 final checkpoint commit `aa23761146f13a963e0c7d15431e9be424846b75`
Feature branch: `feature/candidate-126-contract-obligation-assignment-ui-2026-12-22`
Pull request: [#141](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/141) (Draft/Open, not merged)

## Finding and correction

The project already contained a shared assignment panel and personal work queue in `app/static/contract_assignments.js`. The remaining user-flow gap was that a user viewing a contract's obligations had no direct action to open that shared panel with the specific obligation selected.

The first Candidate 126 attempt introduced a second static panel using the same DOM ID as the dynamically-created shared panel. Browser CI showed that the existing module then skipped creation of its form, leading to null-element `addEventListener` errors in both contract and commercial E2E tests. The duplicate static panel was removed; Candidate 126 now reuses the established panel. This avoids duplicate UI/persistence logic.

## Final behavior

- Open/in-progress obligation rows in the selected contract table show a `تخصیص مسئول` action.
- The action opens the existing shared assignment panel with the exact selected contract/obligation preselected.
- The established panel loads active members of the current company and displays names only, without email or session data.
- Assignment and unassignment both use the established API and persistent `Idempotency-Key` flow.
- After a successful write, both the shared queue and the selected-contract obligations list are refreshed.
- The existing personal work queue remains the single source of assignment UI and persistence.

## Browser E2E

The authenticated Chromium contract lifecycle creates an obligation in the selected contract, opens the shared panel from that exact row, assigns the active same-company manager, verifies HTTP 200 and Idempotency-Key, and verifies the row shows `تخصیص دارد`. The obligation appears in the manager's personal queue. The specialist returns to the contract, clears the assignee, verifies `assigned_user_id: null` and checks the row returns to `تخصیص نیافته`.

## Exact-head verification

GitHub Actions run #1357 / ID `51160982679` on exact final branch head `9af4550d0c02326a352a857e6db0bd0a35c6e28a` completed successfully in all four jobs:
- Linux/SQLite + pytest: PASS
- PostgreSQL 16 integration: PASS
- Chromium authenticated browser E2E: PASS
- Windows smoke: PASS
- Docker Compose/PostgreSQL runtime smoke: PASS
- Dashboard JavaScript syntax checks: PASS

Earlier runs #1339/#1342 exposed the duplicate DOM ID. The issue was diagnosed from browser logs and removed by reusing the existing panel. The final exact-head run has no browser listener errors.

## Artifact integrity and local test delivery

Artifact IDs from run #1357:
- Windows Portable: `17591150888`
- Source Manifest: `17590604508`
- Source Bundle: `17590273385`

Verification:
- Source ZIP: 204 entries, CRC PASS, nested SHA-256 `caf994669c28c5621881c07ee89b741f1ae9cfcf2a3128586887c54a2e1058bd`.
- Source Manifest: 191/191 hash matches; missing=0; mismatch=0; SHA-256 `05a24b368f60dfab2cc0cc69f9461bcc92e7ad4dcb8d6117b3bc9b59d7a56c58`.
- Windows Portable ZIP: 1,518 entries, CRC PASS; nested SHA-256 `2bb72cbeb2627865a71bca15656ccdfac36d2368700ba99cf0e89af06db42a0a`.
- Portable SHA256SUMS: 1,512/1,512 verified; missing=0; mismatch=0.
- Consolidated local package: `HoldingSmart_Candidate126_Local_Test_Delivery_2026-12-22.zip`, 45,158,591 bytes, SHA-256 `132b705f1c8ae6eeb1148860164b757802101e29473c55749bc29c305b4985af`.

## Scope and release boundary

- No schema, migration or new table.
- No backend authorization/API semantics changed.
- Same-company active membership, specialist-role checks, obligation state constraints, audit and idempotency remain server-side.
- The Portable package is Windows single-user, SQLite and loopback only. PostgreSQL was tested in CI/Compose but this is not a production deployment.
- Production remains NO-GO pending independent security/penetration testing, SSO/MFA, externally protected immutable audit, backup/restore/DR, monitoring/runbooks, 20+ company / 500+ user load/soak, owner decisions and UAT.

## Repository status note

This report file was created directly on `main` by the file-creation action. That main commit is documentation-only; no Candidate 126 product source or runtime code is merged to `main`. PR #141 remains Draft/Open on its feature branch and has not been merged.
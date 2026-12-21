# Candidate 118 — Version-aware draft contract metadata editing

Date: 2026-12-22
Project: `Holding_Smart_Project_v0.9.1`
Parent: Candidate 117 branch `feature/candidate-117-windows-auto-port-2026-12-21`
Parent head: `04074b0243798c969cd1f0be2629dbb9a60987a3`
PR: #133 (stacked on Candidate 117; do not merge independently of its parent chain).

## 1. Why this candidate exists

Candidate 116's handover recorded finding CON-014: the application could create and register a contract, but did not expose an independent, version-aware way to correct contract metadata while the contract remained a draft. Candidate 118 implements that missing path without rebuilding the contract module or mutating submitted/approved records.

## 2. Implemented behavior

### API
- New endpoint: `PATCH /api/contracts/{contract_id}/metadata`.
- New Pydantic payload: `ContractMetadataUpdate`; it requires company scope, the complete metadata replacement, and `expected_current_version`. Unknown keys are rejected.
- Authorization is checked before reading or mutating the tenant-owned contract; minimum role is the existing `specialist` permission. The real hierarchy remains user, specialist, manager and senior_manager.
- The record is locked for the transaction (SQLite immediate transaction; PostgreSQL row lock). A stale expected version returns HTTP 409.
- Only an active draft can be edited. In-review, approved and archived states are rejected.
- A successful metadata correction creates the next contract version, copies the prior body snapshot, updates the root metadata, and leaves the old version row intact. The new version remains draft.
- Company/contract number uniqueness remains enforced by the existing constraint; conflicts return HTTP 409.
- Idempotency claim, new version row, metadata update, hash-chained audit event `contract.metadata_updated` and stored response are committed in one transaction. A replay returns the original response; a changed request with the same key conflicts.

### UI
- The contract register exposes a metadata edit action only for active drafts.
- Selecting a row loads its metadata and the exact current version into the existing contract form.
- The form changes to an explicit edit state and offers cancel. A successful save resets the form, refreshes the register and version/document/signature/archive-readiness panels.
- The UI sends the version precondition and a stable idempotency key; it never sends hidden form state as unknown API fields.

## 3. Tests added
- SQLite/API: version creation, body snapshot carry-forward, root metadata update, audit record, idempotent replay, stale version conflict, duplicate contract number rollback, and rejection outside draft state.
- Access control: user role is denied, another company's manager is denied, the owning company's manager is permitted.
- UI regression: checks active-draft action, edit form state, PATCH path, expected-version submission and idempotency handling.
- PostgreSQL 16 integration: two concurrent identical edits must create exactly one version and one audit event; the second request replays the first response; stale edits conflict.
- Chromium browser E2E: create a contract from a published template, edit its draft metadata in the browser, verify the next version and changed contract number, then proceed through the existing approval/signature/archive lifecycle.

## 4. Integrity and release boundaries
- No new migration is intended: existing `contracts`, `contract_versions`, `api_idempotency_records` and append-only `audit_events` are reused.
- A metadata correction creates a new version; no old contract version, approval decision, signature item or document is overwritten.
- The endpoint is a metadata correction path, not an alternate approval/signature/archive path.
- Candidate 118 is not accepted until all required CI jobs pass on its exact head commit.
- Candidate 117 passed all four required CI jobs (Linux tests, PostgreSQL 16 integration, Chromium browser E2E and Windows smoke) on commit `04074b0243798c969cd1f0be2629dbb9a60987a3`; this is the parent baseline only and is not evidence for Candidate 118.
- Candidate 116/117 release chain remains stacked; PR #129 and PR #132 remain draft/unmerged. Candidate 118 PR #133 is also stacked and draft.

## 5. Next remaining module work
- Reconcile the full write-endpoint inventory for idempotency coverage; do not assume that the new metadata endpoint completes all write paths.
- Close DOC-001 only after field requiredness is approved per template type; do not guess legal/business required fields.
- Continue the procurement/receiving and contract integration UAT by source-owner-approved scenarios.
- Keep external source intake and certified KPI gates fail-closed until actual system owners, permissions, endpoint contracts and evidence are admitted.
- Production remains NO-GO pending independent security testing, identity/SSO/MFA, WORM audit retention, encrypted off-site backup and DR tests, representative 20+ company/500+ user load, operational runbooks and business UAT.

## 6. Status
Candidate 118 implementation is committed to its feature branch. CI result is pending; do not label the candidate merged, releasable or production-ready.

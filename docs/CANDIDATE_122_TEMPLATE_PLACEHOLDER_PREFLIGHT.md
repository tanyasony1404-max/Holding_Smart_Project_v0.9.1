# Candidate 122 — DOC-001 template placeholder preflight

Date: 2026-12-22
Parent: Candidate 121, `45d423eb2e3b3de2868ceaf2ea9be335f3b53191`
Branch: `feature/candidate-122-template-placeholder-preflight-2026-12-22`

## Finding carried forward from DOC-001

The renderer supports a finite allowlist of placeholders. A known placeholder whose contract/context value is empty is currently rendered as blank. The project record explicitly says that mandatory/optional field rules by contract/template family have not yet been approved by the legal/business owner. This candidate must not infer those requirements from category names or contract types.

## Implementation

### Placeholder inspection primitive
`app/document_generation.py` adds `inspect_template_placeholders(body, context)`:
- returns referenced field identifiers, known fields with empty values, unknown field identifiers, malformed syntax indicator, and whether the current deterministic renderer can process the body;
- checks the existing one-million-character template limit;
- does not return contract values or template body text;
- does not classify any field as legally/business mandatory;
- `render_template_text` now reuses the same inspection result, preserving existing behavior: unknown/malformed placeholders are rejected; known empty values remain rendered as blank until an approved policy exists.

### Company-scoped API
New read-only endpoint:
`GET /api/contracts/{contract_id}/documents/template-preflight?company_id=...`

The endpoint:
- requires the same `specialist` role/company membership as document generation;
- reads the contract's current immutable version snapshot and exact source-template version recorded on the contract;
- validates that the contract snapshot still matches that template version;
- validates publication provenance and personal-template owner scope;
- returns only field names/status; no contract values or template body;
- returns `requiredness_assessed=false`, `requiredness_policy=not_configured`, and `empty_fields_are_blocking=false` explicitly.

Status:
- `ready`: no empty known placeholders and no rendering blockers;
- `warning`: known placeholders are empty; generation is still permitted after user acknowledgement;
- `blocked`: unknown placeholders, malformed syntax or oversized template; generation is not permitted by existing renderer rules.

### Persian RTL UI
The Word/PDF generation buttons call the preflight first. For empty known placeholders, the UI displays a Persian confirmation identifying the blank fields and explains that requiredness has not been assessed because no approved policy exists. The user can cancel or continue. Unknown/malformed placeholders stop the flow with a clear explanation. The existing generation endpoint remains authoritative and rechecks the underlying snapshot/state before document creation.

## Tests added

- Pure helper tests for known empty values, unknown fields and malformed placeholder syntax.
- API test proving empty known fields are reported by identifier only, requiredness remains unassessed, and document generation remains possible after advisory warning (backward compatibility).
- API tests proving unknown/malformed placeholders are marked blocked and the existing renderer still rejects them.
- Authorization test: ordinary `user` cannot call preflight; `specialist` remains the minimum role.
- Dashboard test: DOCX/PDF controls call preflight and ask for confirmation.
- PostgreSQL integration test: successful preflight on the correct tenant/company and denial for a non-member company.
- No migration or new persistent table was added.

## Non-goals and owner decisions

This candidate does not define:
- required/optional fields per contract type or template category;
- legal validity or enforceability of any clause;
- automatic rejection of empty fields;
- legal jurisdiction, signer authority, retention/Legal Hold policy;
- a new AI/OCR or semantic clause validation engine.

DOC-001 requiredness remains OPEN pending approved, versioned policy from legal/business owners. Once approved, a separate change can introduce an explicit versioned field-rule schema and acceptance tests. Until then, preflight is deliberately advisory for empty known values.

## Acceptance gates

Candidate 122 must pass exact-head Linux/SQLite, PostgreSQL 16, Chromium browser E2E and Windows Portable smoke CI. CI status, artifacts and SHA-256 receipts will be recorded after the run. No production readiness is implied by a green candidate CI.

Production remains NO-GO pending independent security assessment, SSO/MFA, externally protected immutable audit, backup/restore and DR drills, monitoring/runbooks, load/soak for more than 20 companies and 500+ users, organization/legal/privacy decisions and business UAT.

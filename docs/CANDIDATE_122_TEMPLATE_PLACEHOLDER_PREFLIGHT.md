# Candidate 122 — DOC-001 template placeholder preflight

Date: 2026-12-22
Parent: Candidate 121 final head, `45d423eb2e3b3de2868ceaf2ea9be335f3b53191`
Candidate 122 is stacked on Candidate 121 and must pass exact-head Linux/SQLite, PostgreSQL 16, Chromium and Windows smoke CI before acceptance.

## Finding carried forward from DOC-001

The renderer supports a finite allowlist of placeholders. A known placeholder whose contract/context value is empty is rendered as blank. The saved project decision says that mandatory/optional field rules by contract/template family have not been approved by the legal/business owner. The application must not infer those requirements from category or contract type.

## Implementation

### Placeholder inspection primitive

`app/document_generation.py` adds `inspect_template_placeholders(body, context)`:
- returns referenced field identifiers, known fields with empty values, unknown field identifiers, malformed syntax indicator, and whether the current deterministic renderer can process the body;
- enforces the existing one-million-character template limit;
- does not return contract values or template body text;
- does not classify any field as legally/business mandatory;
- `render_template_text` reuses the inspection result, preserving existing behavior: unknown/malformed placeholders are rejected; known empty values remain rendered as blank until an approved policy exists.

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
- `warning`: known placeholders are empty; generation remains permitted after explicit user acknowledgement;
- `blocked`: unknown placeholders, malformed syntax or oversized template; current rendering rules reject the document.

### TOCTOU protection for the preflight

The endpoint returns `contract_version`. Both DOCX and PDF generation accept optional `expected_current_version`:
- the current version is checked under the generation transaction/lock before rendering or persisting a document;
- when the submitted version differs, the API returns 409 and asks the user to rerun preflight;
- the UI passes the exact version returned by the preflight to the generation request.

This avoids a time-of-check/time-of-use gap in which another user updates the draft after the preflight warning was displayed.

### Persian RTL UI

The Word/PDF generation buttons call preflight first. For empty known placeholders, the UI shows a Persian confirmation identifying blank fields and explains that requiredness is not assessed because there is no approved policy. The user can cancel or continue. Unknown/malformed placeholders stop the flow with a clear explanation. The generation endpoint remains authoritative and rechecks draft state, company scope, template provenance and expected version.

## Tests added

- Pure helper tests for known empty values, unknown fields and malformed syntax.
- API test proving empty known fields are reported by identifier only, requiredness remains unassessed, and document generation remains possible after advisory warning (backward compatibility).
- API tests proving unknown/malformed placeholders are marked blocked and the existing renderer still rejects them.
- Authorization test: ordinary `user` cannot call preflight; `specialist` remains the minimum role.
- Dashboard test: DOCX/PDF controls call preflight, ask for acknowledgement and pass `contract_version` back to the server.
- Stale-version test: preflight at v1, metadata update to v2, DOCX and PDF generation with expected v1 both return 409 and persist no document; fresh preflight at v2 then permits DOCX generation.
- PostgreSQL integration test: successful preflight on the correct tenant/company, denial for non-member company, and DOCX/PDF generation pinned to the returned version.
- No migration or new persistent table was added.

## Non-goals and owner decisions

This candidate does not define:
- required/optional fields per contract type or template category;
- legal validity or enforceability of any clause;
- automatic rejection of empty known fields;
- legal jurisdiction, signer authority, retention/Legal Hold policy;
- an AI/OCR or semantic clause validation engine.

DOC-001 requiredness remains OPEN pending approved, versioned policy from legal/business owners. Once approved, a separate change can introduce an explicit versioned field-rule schema and acceptance tests. Until then, preflight is deliberately advisory for empty known values.

## Acceptance gates

Candidate 122 must pass exact-head Linux/SQLite, PostgreSQL 16, Chromium browser E2E and Windows Portable smoke CI. No production readiness is implied by a green candidate CI.

Production remains NO-GO pending independent security assessment, SSO/MFA, externally protected immutable audit, backup/restore and DR drills, monitoring/runbooks, load/soak for more than 20 companies and 500+ users, organization/legal/privacy decisions and business UAT.

## Exact-head CI and artifacts — run #1307

Final branch head: `074258168faa8ac4c3c03090c7e13b6a4ef1ab2b`
GitHub Actions run #1307 / ID `50909052492`: conclusion=success.
- Linux/SQLite and primary suite: 21/21 successful steps.
- PostgreSQL 16 integration: 15/15.
- Chromium browser E2E: 10/10.
- Windows smoke: 15/15, including SQLite tests, local launcher/API verification, self-contained Portable build and executable smoke test outside the source checkout.

All jobs passed on the exact final branch head.

### CI artifact checksums

- Source Bundle `HoldingSmart_Candidate122_Source_Bundle_CI1307.zip`, artifact ID `17484172347`, 632,876 bytes; outer SHA-256 `c09c652b7ed20d94e2bd25fed3a211c6f2a3959bd3b52d7221d6ff72eb4dbcee`; nested source archive SHA-256 `770db3e9ed84e0440e01b4cb4b1fc16ff0f1566d8d99b3d8ec3806963355a6da`.
- Source Manifest `HoldingSmart_Candidate122_Source_Manifest_CI1307.zip`, artifact ID `17483957741`, 9,601 bytes; outer SHA-256 `5ab4c940bf6871f47945e0ced7aa118679c73b59736f4da47d9ba556ef50a308`.
- Windows Portable CI wrapper `HoldingSmart_Candidate122_Windows_Portable_CI1307.zip`, artifact ID `17485336934`, 44,507,818 bytes; outer SHA-256 `daa7fc27375a2770dcb79d14a4b73a6b3b15b92a50e663d73068079aa6e71816`; nested portable archive SHA-256 `b3d0ac9639dc9e0ca5be33ed95e9c53aa7d0d3571a683f6c04679af044c948b9`.
- CRC: outer and nested ZIP archives passed. Nested source archive has 200 entries; the manifest has 187 records, missing=0 and mismatch=0. Nested Portable archive has 1,518 entries, CRC OK.

### User test package assembled

`HoldingSmart_Candidate122_Test_Delivery_CI1307.zip` (46 MB) is an assistant-assembled convenience wrapper containing the flattened Windows Portable, CI source bundle, CI manifest, a SHA-256 text file and Persian local-test guide. SHA-256: `41aa0c828132a28a760eeae9c43f4a5e8f802fa0aaf31adb0c7cfb4d15e292d2`.
Standalone Windows Portable: `HoldingSmart_Candidate122_Windows_Portable_Standalone_CI1307.zip`, SHA-256 `b3d0ac9639dc9e0ca5be33ed95e9c53aa7d0d3571a683f6c04679af044c948b9`.
Source Bundle outer archive: SHA-256 `c09c652b7ed20d94e2bd25fed3a211c6f2a3959bd3b52d7221d6ff72eb4dbcee`.
Manifest outer archive: SHA-256 `5ab4c940bf6871f47945e0ced7aa118679c73b59736f4da47d9ba556ef50a308`.

The portable build remains a local Windows development/demo package using SQLite and loopback only. It is not a PostgreSQL multi-user production release.

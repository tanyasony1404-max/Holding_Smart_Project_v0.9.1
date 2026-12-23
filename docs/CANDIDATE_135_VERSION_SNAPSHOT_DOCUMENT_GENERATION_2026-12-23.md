# Candidate 135 — Generate documents from immutable contract-version metadata

## Defect
Candidate131 added `contract_versions.metadata_snapshot_json` for newly created contract versions. The preflight, DOCX and PDF paths still used mutable fields from the current `contracts` master row for placeholder substitution. That meant the immutable metadata snapshot was not yet the source of truth for document rendering.

## Change
- Read `metadata_snapshot_json` from the exact current `contract_versions` row in preflight and both generation endpoints.
- Validate the JSON object against the exact current `ContractMetadata` field set and Pydantic schema.
- Build placeholder context from the validated version metadata. Use the version's `title_snapshot` for title; retain stable contract identity values such as company, contract number and creation timestamp from the contract row.
- Do not infer/repair missing historical values. A missing, legacy `{}`, partial or invalid snapshot returns HTTP 409 with guidance to review the current draft and create a new version before generating a document.
- Preserve template ID/version provenance, exact template release body/name/category, stale-version checks, empty-field acknowledgement and draft-only semantics.

## Tests
- Parameterized DOCX/PDF API test deliberately blanks the mutable contract master field and verifies preflight and generated file still use the version-pinned snapshot.
- Legacy-schema test simulates a pre-migration-040 database, verifies startup adds `{}` without rewriting history, and confirms preflight and both generation endpoints block until a new version is created.
- Existing template re-publication, encrypted storage, audit, role and stale-preflight tests remain in the suite.

## Boundaries
No migration or historical data rewrite. No contract number/title policy changes. No legal required/optional placeholder rules. No approval/signature/archive behavior change. Exact CI result is pending.

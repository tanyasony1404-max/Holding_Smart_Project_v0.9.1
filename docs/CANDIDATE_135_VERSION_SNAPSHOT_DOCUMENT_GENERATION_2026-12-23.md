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
No migration or historical data rewrite. No contract number/title policy changes. No legal required/optional placeholder rules. No approval/signature/archive behavior change.

## Verification
- Exact-head CI #1411 / run ID `51376165074` on commit `72f4f9a9c0a3da0e4afeaba53f49ee7665a8e2ac`: SUCCESS — all four jobs (Linux/SQLite, PostgreSQL 16 integration, authenticated Chromium E2E, Windows smoke/portable launcher and out-of-checkout EXE smoke). Linux: `326 passed, 58 skipped, 1 warning`. [Run](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51376165074). Artifacts: source bundle `17682085403` (706,880 bytes; SHA-256 `7628beec2b6f021737e79c427176b6602dba6c7028bc848df1dd090b848763f9`), source manifest `17680589605` (10,797 bytes; SHA-256 `8954d30a73a7d631a03b6686e17837e71d161bbc15fb7469fa899ce4e5d7b6a7`), Windows Portable `17681811282` (44,492,983 bytes; SHA-256 `9e3f9de59a84e45abe5a96decac01a6cfd6c2d09eefbb5a668672499777166c2`). These are GitHub artifact ZIP digests; binary content has not been independently downloaded/rehashed outside CI.

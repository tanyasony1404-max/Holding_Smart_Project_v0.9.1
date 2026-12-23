# Candidate 133 — Server-enforced acknowledgement for empty template placeholders

## Scope
This change closes the gap between the browser preflight confirmation and the contract-document API. It applies the same acknowledgement requirement to DOCX and PDF generation.

## Behavior
- The template preflight continues to report known empty placeholders separately from unsupported or malformed placeholders.
- Empty fields do not become legally mandatory: no required/optional rule is inferred and no contract-family policy is created.
- When a known placeholder is empty, document generation returns HTTP 409 unless the caller explicitly sends `acknowledge_empty_fields=true`.
- After acknowledgement, the existing draft output behavior is preserved: the known empty value remains blank. The generated-document audit event records the number of empty placeholders and whether acknowledgement was given.
- When no known placeholders are empty, document generation does not require the acknowledgement flag.
- The existing immutable published-template snapshot and `expected_current_version` stale-preflight guard remain in force.

## Verification
- Added API tests for both DOCX and PDF endpoints: missing acknowledgement is rejected without creating a stored document; explicit acknowledgement permits draft generation.
- Extended the preflight test to verify the API gate and the audit evidence.
- Extended the dashboard source test to require the acknowledgement query parameter in both document-generation flows.
- Exact-head CI #1399 / run ID `51373889824` on commit `c13fb3d9e2e32bf13d60e0b71cd90d106e89a23f`: SUCCESS — all four jobs (Linux/SQLite, PostgreSQL 16 integration, authenticated Chromium E2E, Windows smoke/portable launcher and out-of-checkout EXE smoke). Linux: `323 passed, 58 skipped, 1 warning`. [Run](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51373889824). Artifacts: source bundle `17680382492` (701,671 bytes; SHA-256 `c3d90ea43da3e7f715bdbf11286e0bfae53d3abfa6eb03693bc78ef96b225857`), source manifest `17679987382` (10,677 bytes; SHA-256 `f5b77b7eb5d06433f85735c38547c6e7f40f34863d13c9e690ace880dd990dbe`), Windows Portable `17679388426` (44,492,806 bytes; SHA-256 `683c4c529823d831d92e70336cd895794005e3f6d3d8f96bd9ce34a723653ca0`). These are GitHub artifact ZIP digests; binary content has not been independently downloaded/rehashed outside CI.

## Boundaries
- No database migration or historical data rewrite.
- No change to approval, signature, archive, contract version, or legal-requiredness policies.
- Draft generation is not contract approval, signing, or authorization to archive.

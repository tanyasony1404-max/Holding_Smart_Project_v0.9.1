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
- Exact CI result is pending and must be recorded only after the branch-head workflow finishes.

## Boundaries
- No database migration or historical data rewrite.
- No change to approval, signature, archive, contract version, or legal-requiredness policies.
- Draft generation is not contract approval, signing, or authorization to archive.

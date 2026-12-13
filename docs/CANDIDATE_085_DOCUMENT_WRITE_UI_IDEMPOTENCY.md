# Candidate 085 — dashboard retry safety for contract document writes

Date: 2026-12-13

## Problem

The document APIs already supported idempotency keys for encrypted uploads and generated DOCX/PDF writes, but the dashboard did not send those keys. If the server committed a document and the browser lost the response, a user retry could create a second attachment or generated file.

## Implementation

- Added a company/contract/operation-scoped UI idempotency-key store in `sessionStorage`.
- Upload requests include the SHA-256 digest of the selected file plus its name, size and MIME type in the logical client fingerprint. Changing the file contents creates a new key even when the file name is unchanged.
- DOCX and PDF generation buttons send an idempotency key bound to the selected company, contract and operation.
- Pending keys remain available through timeouts, network errors and failed list refreshes. They are cleared only after the write succeeds and the contract document list refreshes; a retry after an uncertain result therefore returns the original document.
- Definitive HTTP 409 responses carry their status onto the client error and clear the stale key, allowing a new attempt after the user resolves the precondition or source-version conflict.
- Upload controls are disabled during the in-flight operation; generation buttons also prevent concurrent clicks.
- Added a Node-based behavior test for key stability, page-reload persistence, independent scopes, changed inputs and scoped clearing. Added dashboard assertions that all three document write paths send the header.

## Release boundary

This change is limited to dashboard request behavior. Encrypted storage, server idempotency, immutable document records, approval stages, independent signature review and archive readiness remain authoritative and unchanged. Candidate 085 is stacked on Candidate 084; do not merge to `main` before the CI run and independent review succeed.

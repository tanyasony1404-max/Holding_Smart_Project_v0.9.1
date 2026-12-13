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

## Validation results

GitHub Actions run `49126696363` completed SUCCESS on code commit `d04cd46de38c6b1dbc4626e4437146d384583ea4`:

- Linux: 216 passed, 37 skipped, 1 warning.
- Windows SQLite: 216 passed, 37 skipped, 1 warning.
- PostgreSQL 16 integration, both Docker builds, Windows launcher smoke and standalone portable EXE smoke: SUCCESS.
- Source Manifest: 156/156 verified. Windows Portable Manifest: 1,510/1,510 verified, no mismatches or missing entries.
- Source ZIP SHA-256: `6cd1ce57520d5844dcfce142581b665d99825c19a57b8f6a01d5ca2d655c91f9`.
- Windows Portable ZIP SHA-256: `285468d6dc9cb5ba6b1da2ff27a6a533717a6de41a8d1b7e14aa3df656f923ca`.
- Combined release bundle SHA-256: `4c8f9211fd63f7f22872e6756a810261b3f5dd028f79387269089a60950d5309`.

## Release boundary

This change is limited to dashboard request behavior. Encrypted storage, server idempotency, immutable document records, approval stages, independent signature review and archive readiness remain authoritative and unchanged. Candidate 085 is stacked on Candidate 084; do not merge to `main` before the CI run and independent review succeed.

# Candidate148 — Dedicated OCR worker identity and canonical audit attribution — 2026-12-25

## Scope

This continuation recovers the local-only Candidate146/147/147.1 security work described in the durable Dropbox project checkpoint and applies it to the latest GitHub-accessible Candidate145.3 source. It is intentionally additive and does not change `main` or rewrite historical migrations.

## Security changes

- Add the company membership role `document_ocr_worker`, with privilege level below ordinary user. SQLite schema creation and legacy upgrade preserve existing memberships while admitting the new role.
- Require the complete role set for an OCR worker identity to equal exactly `{document_ocr_worker}`. An account with a human or any other additional role is denied.
- Require an active account. SQLite resolves the canonical email directly from the active `auth_users` record. PostgreSQL resolves it through a narrow `SECURITY DEFINER` function bound to the signed current-user context.
- Restrict queue claim, lease renewal, completion, failure and pinned source-document reads to the dedicated OCR service identity. Enqueue/status remain specialist-facing; human approval/rejection remains manager-facing.
- The worker environment email is no longer trusted for audit attribution; audit actor email is replaced with the canonical database value.
- Add PostgreSQL ACL regression assertions: lookup owner can select `auth_users`; the runtime API role cannot; runtime may execute the canonical resolver; PUBLIC cannot execute it.

## Migration plan

- `046_document_ocr_worker_service_identity.sql` adds the dedicated service role to the membership constraint.
- `047_ocr_worker_identity_resolution.sql` adds `holding_private.current_authenticated_user_email()` owned by `holding_auth_lookup`, revokes PUBLIC execution, and grants execution to `holding_app`.
- Fresh integrated installation order is `043 → 044 → 045 → 046 → 047`.
- Do not backfill or renumber these migrations on a database with a later migration already applied. Inspect its actual `schema_migrations` history and use a reviewed forward-only migration if required.

## Tests added/updated

- SQLite legacy authentication schema upgrade adds the new OCR service role and preserves existing role membership.
- SQLite OCR identity tests reject specialist and mixed-role identities, reject inactive accounts, and prove that the configured email is ignored in favor of the canonical database email.
- PostgreSQL integration test covers canonical database email and rejection of a mixed-role account.
- PostgreSQL restore/ACL regression checks exact 47-migration history, function ownership, lookup/runtime table privileges and PUBLIC function execution.

## Release boundaries

The Candidate145.3 exact-head CI evidence does not transfer to Candidate148. Candidate148 requires its own CI for Linux, PostgreSQL 16, Chromium, OCR engine and Windows Portable/installer. A local selected-test pass is not equivalent to exact-head CI. Production remains NO-GO until tenant key isolation, malware scanning/quarantine, independent security review, legal OCR accuracy benchmark, SSO/MFA, KMS/secret lifecycle, SBOM/signing/provenance, load/soak, backup/DR and UAT are evidenced.

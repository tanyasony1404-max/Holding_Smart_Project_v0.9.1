# NEXT TASK — Holding Smart v0.9.1

Current source line: Candidate145.1 PR #162, latest verified exact-head build from GitHub Actions run #1698. PR #162 remains Draft/Open/Unmerged and is stacked on PR #161. No merge to main has occurred.

## Immediate engineering queue

1. Synchronize the tracked `MANIFEST.sha256` with the generated 239-file Candidate145.1 source manifest, commit the exact generated file, then run manifest verification from a clean checkout without regenerating it.
2. Reconcile integration order before shared PostgreSQL migration application: PR #157 introduces migration 044 for supplier CSV; the PR #159 OCR chain introduces migration 045 without that 044; include the migration-history/sequence guard from PR #160 in the reviewed branch chain. Do not edit or renumber any migration already applied in an environment.
3. Investigate historical intermittent SQLite startup-lock stalls with connection/transaction ownership evidence and deterministic regression tests; do not hide the issue with longer timeouts.
4. Continue approved-text-only full-text search (MR-016): tenant-scoped indexing/query, only human-approved OCR text, versioned Persian/Arabic normalization, result limits and audit events. Keep malware scanning/quarantine as a separate security control.
5. Maintain matching exact-head source, Windows portable and manifest artifacts; verify ZIP CRC and all embedded hashes from clean extraction, then upload the same-run bundle to Dropbox.

## Release blockers

- Independent security assessment and penetration test.
- SSO/MFA, KMS/secret lifecycle and key rotation/recovery.
- SBOM, artifact provenance and signed release.
- WORM/off-host audit retention and DR/restore exercise.
- Load/soak evidence for 20+ companies and 500+ users.
- Manual Persian UAT, accessibility assessment and owner sign-off.

`GO-LIVE=NO-GO` until all applicable gates are closed with evidence. Project completion percentage remains unreported until a weighted WBS is approved.

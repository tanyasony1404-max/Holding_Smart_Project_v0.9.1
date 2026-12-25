# NEXT TASK — Holding Smart v0.9.1

Current source line: Candidate145 exact head `f36be1e41d5206da8c9373b7e75cce7dcd3efc52` plus Candidate145.1 OCR-worker exit/backoff correction in the stacked draft PR.

## Immediate engineering queue

1. Run exact-head CI on Candidate145.1: Linux/SQLite, PostgreSQL 16, Chromium E2E, Windows smoke/portable/installer, and live Tesseract/Poppler with Persian and English traineddata.
2. Rebuild source, Windows portable and manifest artifacts from the same exact passing commit; extract each archive and verify every SHA-256 entry and ZIP CRC.
3. Investigate intermittent local SQLite startup-lock reports at connection/transaction level; do not increase timeouts or mark the defect fixed without a reproducible root cause.
4. Continue MR-016 separately: approved-text-only full-text search, versioned Persian/Arabic normalization, query bounds and tenant-scoping tests. Keep malware scanning/quarantine as a separate security control.

## Release blockers

- Independent security assessment and penetration test.
- SSO/MFA, KMS/secret lifecycle and key rotation/recovery.
- SBOM, artifact provenance and signed release.
- WORM/off-host audit retention and DR/restore exercise.
- Load/soak evidence for 20+ companies and 500+ users.
- Manual Persian UAT, accessibility assessment and owner sign-off.

`GO-LIVE=NO-GO` until all applicable gates are closed with evidence. Project completion percentage remains unreported until a weighted WBS is approved.

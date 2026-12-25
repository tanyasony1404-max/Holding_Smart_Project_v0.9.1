# Candidate145.3 — Supplier CSV and OCR branch integration — 2026-12-25

## Purpose

This candidate combines the bounded supplier CSV import from PR #157 with the Candidate145.2 migration history guard, signed ZIP preview hardening, and Candidate145.1/145 OCR worker/provenance line. It remains a separate integration branch; no main-branch merge is implied.

## Integrated scope

- Supplier CSV only: UTF-8/UTF-8-BOM, maximum 2 MiB and 500 rows, preview before writes, encrypted source and row payloads, tenant-scoped append-only batch/row/decision/result/event records, explicit duplicate resolution, row-level commit, source download and cancel.
- Migration 044 adds the supplier import ledger, tenant RLS/FORCE RLS and minimum application-role privileges. Migration 045 adds OCR document extraction provenance and review. For a fresh install, migration 044 must be applied before 045.
- Candidate145.2 migration catalog guard prevents missing/renamed applied history, duplicate sequence numbers, malformed filenames and late lower-numbered pending migrations.
- Signed ZIP preview token decoding rejects non-canonical Base64URL aliases.
- CSV formula-prefix validation now covers phone as well as other fields. A leading plus is allowed for international telephone numbers only when the remaining characters match phone syntax; formula-like payloads are rejected before commit.

## Explicit non-goals

This candidate does not provide XLSX, general ZIP/ETL import, contract bulk migration, generic column mapping, cross-domain reconciliation, automated duplicate merging, malware scanning/quarantine, or human UAT sign-off. The Windows Portable EXE continues to use SQLite and localhost for single-PC testing; it is not the PostgreSQL multi-user production deployment. Tesseract, Poppler, traineddata and the separate OCR worker are not bundled in the portable executable.

## Migration safety

Do not backfill migration 044 into an existing database whose `schema_migrations` already contains 045 but not 044. Inspect the database history, stop the upgrade, and prepare a separately reviewed forward-only migration (for example 046). Do not rename, renumber or edit an applied migration.

## Validation status at branch preparation

Candidate145.2 exact-head CI #1709 passed all five jobs. Candidate142 PR #157 exact-head CI #1618 passed all four jobs. Candidate145.3 local focused regression tests and source validators passed in the integration worktree, but the exact Candidate145.3 GitHub CI is pending. The integrated branch must not be described as fully CI-verified until its own exact-head workflow succeeds.

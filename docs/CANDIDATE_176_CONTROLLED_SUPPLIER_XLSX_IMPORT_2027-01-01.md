# Candidate176 — Controlled XLSX supplier import — 2027-01-01

## Purpose and requirement link

This bounded change extends the existing tenant-scoped supplier CSV import workflow to accept standard \`.xlsx\` workbooks. It advances MR-017 (Excel/CSV migration) without creating a generic ETL system or mixing supplier data with contract records. The existing CSV endpoint and behavior remain supported.

## Supported input contract

- File size remains limited to 2 MiB; at most 500 data rows and 20 columns.
- Exactly one visible worksheet is required. Hidden/multiple sheets and merged cells are rejected.
- Formula and Excel error cells are rejected before creating an import batch. Macro-bearing and external-link archives are rejected.
- XLSX ZIP members are bounded by 128 entries, 16 MiB total expanded data, 8 MiB per member and a 100:1 maximum compression ratio. Only stored/deflated members are accepted; encrypted members, duplicate names, path traversal, absolute paths and symlink entries are rejected.
- CSV and XLSX both use the same Persian/English header aliases, SupplierCreate normalization, company-scoped duplicate checks, human duplicate decisions, AES-GCM source/row retention, append-only ledger, audit transaction and idempotent terminal commit.
- Integer identifier cells (supplier code, national ID, phone) must be stored as Text, or have a pure zero mask such as \`000000\`; an unformatted numeric cell becomes a row-level validation error so leading zeroes are not silently lost. Text values preserve \`+\` prefixes.
- Original source download is content-preserving and tenant-authorized. The original \`.source.csv\` route remains for existing clients; the generic \`/source\` route serves the source media type based on the stored original filename.

## UI and distribution

The Persian supplier import form accepts \`.csv\` and \`.xlsx\`, shows the preview before any supplier write and downloads the retained original file. The form ID remains unchanged for existing browser flows. Windows Portable collection includes \`openpyxl\`, \`et_xmlfile\` and \`defusedxml\`; CI syntax-checks \`supplier-lifecycle.js\`.

## Database and migration boundary

No schema or migration change is introduced. Existing \`import_batches\`, row, decision, result and event ledgers from migration 044 are reused. The XLSX parser only adapts the worksheet rows into the established CSV validation pipeline; the encrypted original bytes are preserved without conversion.

## Validation performed

- Local compileall, JavaScript syntax check and requirement traceability validator — PASS.
- Targeted import/UI/dashboard regressions — 46 passed locally.
- Exact-head CI #1902 / run \`53190893729\` on \`c41bd3aebadb5b8980717a1165dc6c8046818b65\` — **SUCCESS 5/5 jobs**.
- Linux full pytest: **538 passed, 68 skipped, 3 warnings**.
- Windows SQLite pytest: **519 passed, 87 skipped, 3 warnings**.
- PostgreSQL 16: 250 users / 250 companies; 500 successful writes, 500 cross-tenant denials, pool max_size=30, pool error delta=0 and final waiting snapshot=0. Single TestClient process; not 501+ / multi-worker capacity evidence.
- Browser E2E, OCR engine, ClamAV/EICAR and restricted OCR worker runtime passed.
- Source manifest 297/297 and Portable 1745/1745 SHA-256 records verified; both ZIP CRC checks passed.
- CI #1900 revealed a route-format mismatch: the CSV alias accepted an XLSX suffix and returned parser error 422 instead of media-type error 415. The endpoint was tightened to bind each route to its file extension; a reverse XLSX-route/CSV regression was added. The corrected exact-head CI #1902 now passes on Linux and Windows.

## Explicit non-scope and release boundary

This is supplier-only XLSX import, not bulk contract import, general Excel mapping, reconciliation or an ETL engine. Legacy \`.xls\`, multi-sheet workbooks, formula evaluation, automatic duplicate merge, arbitrary data transformation and unapproved source-system mappings are out of scope. XLSX success does not establish Persian legal/commercial UAT or general import acceptance. Existing \`GO-LIVE = NO-GO\` gates remain unchanged.


## Browser filename regression and XLSX E2E — 2027-01-01

CI #1903 exposed that source download naming had regressed: CSV downloads used the original uploaded name instead of the compatible \`supplier-import-source.csv\`. The UI guard was restored; XLSX continues to retain its safe original filename. The CI #1904 authenticated browser test passed after this compatibility repair. A further E2E assertion is now added to cover XLSX upload → preview → original-source download name → cancel, alongside the existing CSV filename assertion. The new exact-head run must pass before the expanded browser evidence is certified.

# Candidate176 — تأیید نهایی exact-head CI #1902 — 2027-01-01

## وضعیت شاخه و آزمون
- Repository: \`tanyasony1404-max/Holding_Smart_Project_v0.9.1\`
- Branch: \`feature/candidate-176-controlled-supplier-xlsx-import-2027-01-01\`
- Code/test head تأییدشده: \`c41bd3aebadb5b8980717a1165dc6c8046818b65\`
- CI #1902 / run \`53190893729\`: **SUCCESS — 5/5 jobs**؛ [مشاهده اجرای دقیق](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/53190893729)
- PR #177: Draft / Open / Unmerged؛ پایه Candidate175؛ هیچ merge به main انجام نشده است. main در زمان کنترل روی \`8253e844975cab34b90dc2a7732295f882aa87ce\` باقی مانده است.

## نتیجه آزمون‌ها
- Linux full pytest: **538 passed, 68 skipped, 3 warnings**.
- Windows SQLite pytest: **519 passed, 87 skipped, 3 warnings**.
- PostgreSQL 16: 250 کاربر احراز‌شده در 250 شرکت؛ 500 write موفق و 500 cross-tenant denial؛ pool max_size=30، peak connections=30، pool error delta=0 و final waiting snapshot=0؛ PostgreSQL max_connections=100. این smoke با یک TestClient process اجرا شده و آزمون 501+ یا چند replica نیست.
- P50/P95/P99 ms در smoke: login 2879.98/4663.10/4721.89؛ contract create 1769.10/1851.27/1874.37؛ supplier create 1229.99/1675.00/1749.34؛ cross-tenant denial 1964.99/2014.85/2027.69. این سنجه‌ها SLA نیستند.
- Browser E2E، Tesseract/Poppler image/PDF smoke، Docker Compose و ClamAV/EICAR و hardened OCR-worker runtime همگی موفق شدند.
- Windows launcher پورت 56789 را در حالت اشغال بودن 8000 انتخاب کرد؛ Portable EXE پورت 56819 را انتخاب کرد؛ Guided installer extraction موفق شد.

## Artifactهای exact-run #1902
Artifactهای GitHub تا 2027-01-31 نگهداری می‌شوند:
- Source bundle ID \`18422880189\`؛ outer SHA-256 \`587f625922e07dc9e161e83a9b9126e82cd6cd0c9ab3035e8262a7a03696dd61\`.
- Source manifest ID \`18422216871\`؛ outer SHA-256 \`30af90730e5c347b835cccea009ce88d5fbaed1c559a07cbc56a5dc676387591\`.
- Windows Portable ID \`18421799954\`؛ outer SHA-256 \`b9675888488e043001f3758102aa484121a8710f7238f96c64895e24531012b0\`.
- Source inner ZIP: 1,054,516 bytes، SHA-256 \`41fdd958d08fc30e14fe9232286cd47387ccf95ac1e6db80260644b868500eca\`؛ CRC PASS و 297/297 manifest records منطبق.
- Portable inner ZIP: 45,805,252 bytes، SHA-256 \`5360b750a8bfd96ccf96c1ab821fe9123680bc41d12a5bd69d76beb06f2668b0\`؛ CRC PASS و 1745/1745 SHA256SUMS verified.

## مرز انتشار و ادامه
Candidate176 مسیر supplier-only XLSX را با preview-before-write، encryption، tenant scope، تصمیم انسانی و idempotent commit به CSV اضافه می‌کند؛ migration/schema تغییر نکرده است. MR-017 همچنان PARTIAL است: legacy XLS، XLSX چندکاربرگی، generic mapping، ورود قرارداد، reconciliation عمومی و UAT دستی بازند.
گیت‌های production شامل 501+ PostgreSQL staging با topology چند worker/replica، soak چندساعته، sizing، security review مستقل، SSO/MFA، TLS/KMS/secrets، backup/restore/DR، retention/quarantine policy، UAT حقوقی/بازرگانی فارسی، accessibility و سازمانی sign-off هنوز بازند.
**GO-LIVE = NO-GO.** درصد کل پروژه بدون WBS وزن‌دار و baseline پذیرش مصوب، قابل محاسبه معتبر نیست.

---

# Candidate175 — final exact-head verification and handover — 2027-01-01

## Final verification state
- Current branch: `feature/candidate-175-replica-worker-pool-budget-2027-01-01`; documentation/checkpoint HEAD before this addendum: `9b3f3c00841a45bccd8d452768f265c72a957506`.
- Code implementation commit: `6bf2f5f865885b4f71dab0c634deb348cc1b7449`.
- Exact-head CI #1893 / run `53181571961`: **SUCCESS 5/5 jobs** on HEAD `9b3f3c00841a45bccd8d452768f265c72a957506`: Linux test, Windows smoke/Portable, PostgreSQL 16 integration, authenticated Browser E2E and OCR engine smoke.
- Linux pytest: **533 passed, 68 skipped, 3 warnings**. Windows SQLite pytest: **514 passed, 87 skipped, 3 warnings**.
- Candidate175 preserves `--max-workers N` and adds mutually exclusive `--max-replicas R --workers-per-replica W`; total API process count is derived as R × W. Invalid, partial and conflicting values are rejected. No schema/migration, runtime pool default, Compose setting or deployment topology changed.
- PostgreSQL 16 smoke: 250 authenticated identities / 250 distinct companies; 500 successful contract/supplier writes and 500 cross-tenant denials; pool max_size=30, peak observed connections=30, pool error delta=0, final waiting snapshot=0, PostgreSQL `max_connections=100`. Peak observed waiters: login 36, contract 10, supplier 10, cross-tenant 10. This is a single-TestClient-process smoke, not 501+ or multi-worker certification.
- P50/P95/P99 client-side latency ms: login 2557.38 / 4050.68 / 4073.44; contract 1675.26 / 1767.24 / 1779.23; supplier 1158.86 / 1649.51 / 1683.07; cross-tenant denial 1981.91 / 2045.74 / 2057.02. These are smoke measurements, not an SLA.
- Windows launcher selected port 51501 while port 8000 was occupied; Portable EXE selected 51528. Guided installer and SHA-256 verification of 1,521 Portable files passed.

## Exact-run #1893 artifacts and checksums
- Source bundle artifact ID `18418194791`, outer size 1,014,328 bytes, SHA-256 `8579867c1618dc41707e9aec1a1d7e51dfd32056bb3ab091648874e251573bac`.
- Windows Portable artifact ID `18418079940`, outer size 44,657,813 bytes, SHA-256 `5d24ae493f28c44d20a89dbf40773d209dc89451169a01d34e7676028ba3aa21`.
- Source manifest artifact ID `18418682627`, outer size 15,417 bytes, SHA-256 `a2f052311086069b7066b206fc457971945399ff8bf5f0c5e3061a5cab6feb6a`.
- Extracted source ZIP: 1,045,575 bytes; SHA-256 `4440384e3194fba8b74b04131bcac979be6977d781d16c4848b9d8e708d32183`; CRC PASS; 310 archive entries; all 296 manifest records exactly match the 296 non-manifest source files.
- Extracted source manifest: 32,016 bytes, 296 records; SHA-256 `bc56ec2ef4a38f53cb5661d6a671cf034b647fcdcbefba601222327377e4c936`.
- Extracted Windows Portable ZIP: 44,920,085 bytes; SHA-256 `eae0120ade465a568b7f1999d2a79413b55451933c53cc4421aec2b4fb80f24e`; CRC PASS; 1,527 archive entries; all 1,521 SHA256SUMS entries match.
- Handover package: `HoldingSmart_Candidate175_Handover_CI1893.zip`, six files, 45,676,536 bytes; SHA-256 `703c737e4ad602abe4c1f497df8a04a999e6abbf057e376bd57a25b1b519ef45`.
- GitHub Actions artifact retention ends 2027-01-31. These binary artifacts were downloaded and verified in the conversation handover; Dropbox Paper stores the status and hashes, but binary ZIP uploads to Dropbox are not claimed.

## Release boundary and next gates
`GO-LIVE = NO-GO`. Pending: isolated 501+ user PostgreSQL staging on the intended multi-worker/replica topology, multi-hour soak, production connection sizing, independent security review, SSO/MFA, TLS/KMS/secrets lifecycle, backup/restore/DR, approved retention/quarantine, Persian legal/commercial UAT, accessibility and organizational sign-off. The Windows Portable is for single-machine SQLite/localhost evaluation only, not a multi-company production deployment. Overall project percentage remains uncertified until an approved weighted WBS and acceptance baseline exist.

---

# Candidate175 checkpoint — 2027-01-01 — authoritative current status

- Current branch: `feature/candidate-175-replica-worker-pool-budget-2027-01-01`.
- Verified code HEAD: `6bf2f5f865885b4f71dab0c634deb348cc1b7449`.
- PR #176: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/176 — Draft/Open/Unmerged, based on Candidate174 branch at `c02cdb8f2a1e33dfceef472dce4071266e0eeb39`. Do not merge without explicit authorization; `main` remains unchanged.
- Exact-head GitHub Actions CI #1892 / run `53180483353`: **SUCCESS 5/5 jobs** (Linux test, Windows smoke/Portable, PostgreSQL 16 integration, authenticated Browser E2E, OCR engine smoke).
- Linux full pytest: **533 passed, 68 skipped, 3 warnings**. Windows SQLite suite: **514 passed, 87 skipped, 3 warnings**.
- Candidate175 extends the pre-deployment PostgreSQL pool-budget validator with a replica-aware input mode: retain `--max-workers N`, or supply `--max-replicas R --workers-per-replica W` and derive total process count as R × W. JSON output reports mode and derived count; incomplete, conflicting, zero/negative and invalid values are rejected. The calculation remains operator-input-only and has no DB schema, runtime pool default, or deployment-topology changes.
- PostgreSQL 16 concurrency smoke in CI #1892: 250 authenticated users / 250 distinct companies; 250 contract + 250 supplier writes = **500 successful writes**; 500 cross-tenant denials; configured pool max 30, observed peak connections 30, pool error delta 0, final waiting snapshot 0, PostgreSQL `max_connections=100`. Peak observed waiters: login 40, contract create 10, supplier create 10, cross-tenant denial 11.
- P50/P95/P99 client-side latency ms in #1892: login 2437.28 / 3874.97 / 3926.61; contract create 1551.75 / 1639.90 / 1670.61; supplier create 1205.39 / 1631.84 / 1650.91; cross-tenant denial 1696.65 / 1752.28 / 1771.59. These are CI smoke measurements, not an approved SLA.
- Windows launcher selected port 64886 while 8000 was occupied; Portable EXE selected 64924. Authenticated health, dashboard/API, SQLite startup, guided installer extraction and all 1,521 Portable SHA-256 entries passed.
- Exact-run artifacts for #1892 (GitHub retention expires 2027-01-31): source outer artifact ID `18416634645`, 1,012,127 bytes, SHA-256 `49066c0d931d2a32e58ab3a43aaf433012a3d21c80a0f0aad708639250d6b26c`; nested source ZIP SHA-256 `9554bd72806b97b34e2490743d2288f70e56ef8ac65350e1942d417df48ebb89`, CRC PASS, 310 entries, 296/296 manifest records valid. Windows Portable outer artifact ID `18417259485`, 44,657,488 bytes, SHA-256 `e1f352d4f88987323d99064eb68b988c0d653a3b491a7a36f88f65e98961d9e8`; nested Portable ZIP SHA-256 `8df4f83c070ff4574c8c830f42607603a1321e6fe4f6b213067b031489c40630`, CRC PASS, 1,527 entries, 1,521/1,521 internal checksums valid. Manifest artifact ID `18416829080`, outer SHA-256 `cc35fef07a381e2dc646a1e80ed3ee394a3c6413c740e0e9921e023d93ceddd9`, extracted manifest SHA-256 `ee64133bd9a86bebe3adb72413668c2fc9b7cb9261bd5f203d3ff2918aea144d`.
- The source manifest was regenerated in CI and verified strictly against the extracted source tree: **296 files, zero missing entries, zero hash mismatches**. The Portable internal `SHA256SUMS.txt` verified **1,521 files, zero mismatches**.
- CI artifacts are stored on GitHub Actions until 2027-01-31; they are not yet confirmed uploaded as binary files to Dropbox. Do not claim Dropbox ZIP storage unless a separate upload completes and is read back.
- The Windows Portable package is a single-machine SQLite/localhost evaluation build, not a multi-company production deployment. The 250-user test uses one TestClient app process; it does not certify 501+ users, true multi-worker staging, multi-hour soak or production capacity.

## Immediate next execution gates

1. Preserve and verify the exact-run #1892 source/Portable/manifest package before the GitHub artifact expiry; create a handover receipt with the outer and inner SHA-256 values.
2. Run an isolated 501+ user PostgreSQL staging workload using the actual maximum replica × workers-per-replica topology and approved synthetic identities; record CPU/RAM, pool/queue pressure, latencies, errors and tenant isolation.
3. Execute a multi-hour soak under representative traffic and validate pool exhaustion, retry/idempotency, memory/CPU, database headroom and failure recovery.
4. Complete independent security review/pentest, SSO/MFA, TLS/KMS/secrets lifecycle, backup/restore/DR, approved retention/quarantine policy, Persian legal/commercial UAT, accessibility and organizational sign-off.
5. Keep `GO-LIVE = NO-GO` until these gates have evidence and formal acceptance. Do not infer the product's overall completion percentage without an approved weighted WBS and acceptance baseline.

---

# Candidate173 checkpoint — 2027-01-01 — authoritative latest status

- Current branch: `feature/candidate-173-pool-telemetry-2027-01-01`.
- Last verified code HEAD before this documentation-only checkpoint: `76fd59bee009ba672dffdd4392c345dd0a5b4abf`.
- Exact-head CI #1880 / run `53168412733`: **SUCCESS 5/5** (Linux full tests, Windows smoke/Portable, PostgreSQL 16 integration, Browser E2E, OCR engine smoke).
- Linux: 510 passed, 68 skipped, 3 warnings. Windows SQLite: 491 passed, 87 skipped, 3 warnings.
- PostgreSQL 250-user run: 250 independently authenticated users across 250 companies; 500 successful contract/supplier writes; 500 cross-tenant reads denied with HTTP 403. Pool max_size 30, peak observed connections 30, pool errors delta 0. Peak observed waiters: login 40, contract 10, supplier 10, cross-tenant denial 11. Final waiting snapshot 0; PostgreSQL max_connections 100.
- Latency P50/P95/P99 ms from CI #1880: login 3208.66 / 5221.53 / 5280.57; contract create 1906.42 / 2026.21 / 2037.19; supplier create 1236.07 / 1763.37 / 1804.44; cross-tenant denial 2150.70 / 2234.86 / 2252.40. CI client-side measures only; not SLA.
- Test topology is one TestClient app process with a process-local connection pool. No 501+ user run, production multi-worker test, network/load-balancer test, or multi-hour soak has been executed.
- Candidate173 updated `tests/test_postgres_multi_user_concurrency.py` to sample pool pressure every 20ms across login, contract create, supplier create and cross-tenant denial phases; captures sample count, peak observed connections/waiters and request/error counter deltas. The 20ms sampler can miss shorter spikes; peak waiter count is observed, not a mathematical upper bound.
- Candidate173 corrected `docs/README_WINDOWS_PORTABLE.md` to be run-neutral and remove stale Candidate169 identity. Regression-string contract failure on intermediate CI #1879 was corrected; exact-head #1880 passed both Linux and Windows suites.
- CI #1880 source manifest contained 292 verified files; Portable internal SHA256SUMS contained 1,521 verified files. Exact-run artifact IDs and digests are in Dropbox Paper revision 17 / PR #174.
- Windows launcher auto-selected port 63376 while 8000 was occupied. Portable EXE outside checkout auto-selected 63413. Authenticated health, dashboard/API, SQLite and guided installer passed.
- PR #174 remains Draft/Open/Unmerged, based on Candidate172. `main` is unchanged; no merge authorized.
- Windows Portable remains single-machine SQLite/localhost evaluation, not multi-user production.
- Dropbox Paper journal revision 17 was saved and read back. Binary ZIP uploads to Dropbox are NOT confirmed.

## Immediate next tasks
1. Re-run exact-head CI after this documentation checkpoint commit and download/verify artifacts from that exact run.
2. Run 501+ concurrency only in isolated, disposable PostgreSQL staging with the real intended multi-worker topology and synthetic identities; do not use production.
3. Perform multi-hour soak, capacity sizing, queue/pool and latency review; evaluate whether login latency / pool wait peak require tuning.
4. Complete security/pentest, SSO/MFA, TLS/KMS/secrets, backup/restore/DR, retention/quarantine approval, Persian commercial/legal UAT, accessibility and organizational sign-off.
5. Keep GO-LIVE NO-GO until all required gates are evidenced and accepted.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` until a weighted WBS and acceptance baseline are approved. Historical Candidate169/Candidate168 checkpoints below are preserved as chronology, not current project status.

---

# Candidate169 checkpoint — 2026-12-31 — latest code HEAD b3db07b47228249c01949495d51753f7922bdf33

- Exact-head CI #1832 / ID `52990010475` on `7d90d443d4380a32ec4bb9bebf62bbd8d3140ef9`: `success`, 5/5 jobs. Exact-run artifacts verified: source ZIP 301 entries/CRC OK; manifest 287/287; Windows Portable ZIP 1,521 entries/CRC OK; `SHA256SUMS.txt` 1,515/1,515; `HoldingSmart.exe` present. Verified handover: `/mnt/data/HoldingSmart_Candidate169_CI1832_Handover.zip`, SHA-256 `9a4cbe15c4e962b6439a5dfb312f782dd7dcdeca54caa737d1ce5c1340d41edb`.
- Current code HEAD `b3db07b47228249c01949495d51753f7922bdf33` includes fail-closed audit and regression coverage for contracts, requests/conversion, obligations/assignments, supplier CSV preview/commit, retention, extraction enqueue, document upload audit retry, quarantine and reconciliation.
- External object-store boundary: encrypted files are retained on uncertain DB/audit failures; metadata/state remains uncommitted; active lease is released; same-key retry is supported. No automatic deletion of orphaned objects was introduced.
- CI #1849 / ID `52991667772` is the exact-head run for `b3db07b47228249c01949495d51753f7922bdf33`. Last poll: Browser and OCR succeeded; test, PostgreSQL and Windows were still running. No failure observed; final conclusion and artifacts are pending.
- CI #1842 / ID `52991024641` on previous document-upload code HEAD `1d746ed7662a1b9987272e04062566de9423d616`: four jobs succeeded, Windows still running at last poll.
- CI #1844 / ID `52991063426` on docs-sync commit `1633eb98ee55ba88e1f1daf3143ada181273db27`: three jobs succeeded; test and Windows still running at last poll.
- CI #1825 failed because of a duplicated import alias in `app/imports.py`; corrected in `e7a6336`, and exact-head CI #1827 passed 5/5. This failure is closed.
- Current source manifest has 287 entries. No database schema or migration change in the audit hardening described here.
- PR #170 remains Draft/Open/Unmerged and targets Candidate168, not `main`. No merge occurred; `main` is untouched.
- Verified handover #1832 is the latest fully successful package; it does not include later document upload/quarantine/reconciliation hardening on this HEAD.
- Windows Portable is single-machine SQLite/loopback evaluation only, not multi-company production. `GO-LIVE = NO-GO` pending independent security review, approved retention/quarantine policy, SSO/MFA, TLS/KMS/secrets, backup/restore/DR, load/soak for 20+ companies and 500+ users, legal/commercial UAT and organizational sign-off.
- Dropbox Paper journal revision 47 saved. Binary upload to Dropbox is not confirmed.

---

# وضعیت جاری checkpoint — Candidate169 — 2026-12-31 (به‌روزرسانی پس از ممیزی fail-closed و CI #1827)

- Current code HEAD before checkpoint synchronization: `1d746ed7662a1b9987272e04062566de9423d616`.
- Exact-head CI #1827 / ID `52989585973` on `6b299b48535364c3183fbb942b3221a068451043`: `success`, 5/5 jobs passed (test, PostgreSQL integration, Windows smoke, Browser E2E, OCR engine smoke). It includes supplier CSV fail-closed fixes and the corrected import alias.
- Exact-run #1827 artifact verification: source ZIP 301 entries/CRC OK; source manifest 287/287; Windows Portable ZIP 1,521 entries/CRC OK; internal `SHA256SUMS.txt` 1,515/1,515; `HoldingSmart.exe` present. Handover: `/mnt/data/HoldingSmart_Candidate169_CI1827_Handover.zip`, SHA-256 `53782a00e9b1550c91e9fb4046c3b23f7fedf858cbfc26e7d94971afe51297a5`. This package does not contain later retention/extraction/document-upload audit tests.
- New fail-closed coverage on current code: contract request submit/conversion; obligation create/assignment; supplier CSV preview/commit; document retention policy creation; OCR extraction queue enqueue; document upload audit-failure retry with external encrypted object retained and same write intent resumed.
- Core modules updated to shared audit fail-closed helper: `app/main.py`, `app/workflow.py`, `app/commercial.py`, `app/contract_signatures.py`, `app/contract_amendments.py`, `app/contract_requests.py`, `app/contract_obligations.py`, `app/contract_assignments.py`, `app/imports.py`, `app/document_retention.py`, `app/document_extraction.py`. `app/documents.py` remains on specialized handling because it writes encrypted objects outside the DB; an audit failure must preserve the object and leave the write intent retryable rather than delete it.
- The #1825 compileall failure was traced to a duplicated alias in `app/imports.py`; corrected in `e7a6336`, manifest refreshed in `6b299b4`, and CI #1827 then passed 5/5.
- CI #1832 / ID `52990010475` on `7d90d443d4380a32ec4bb9bebf62bbd8d3140ef9`: test, PostgreSQL, Browser and OCR jobs succeeded; Windows smoke was still running at last poll.
- CI #1837 / ID `52990623656` on current code HEAD `03db003640c00b9b2571305fbfd8076f8b823a7a`: Browser, PostgreSQL and OCR jobs succeeded; test and Windows jobs were still running at last poll. No failure observed; no final success claim yet.
- Current source manifest has 287 entries. No database schema or migration changes were introduced by the audit hardening described here.
- PR #170 remains Draft/Open/Unmerged and targets Candidate168, not `main`; no merge has occurred and `main` is untouched.
- Windows Portable is a single-machine SQLite/loopback evaluation package only, not multi-company production. `GO-LIVE = NO-GO` pending independent security review, approved retention/quarantine policy, SSO/MFA, TLS/KMS/secrets, backup/restore/DR, load/soak for 20+ companies and 500+ users, legal/commercial UAT and organizational sign-off.
- Dropbox Paper journal is revision 44; text journal saved. Binary uploads to Dropbox are not confirmed.

---

# وضعیت جاری checkpoint — Candidate169 — 2026-12-31 (CI دقیق #1801 موفق؛ کد و بسته‌ها تأیید شدند)

- Exact source commit: `53793a024881e730713a07b2b589245120131db0`.
- GitHub Actions run #1801 / ID `52984992266`: `success`; all five jobs passed: `test`, `postgres-integration`, `windows-smoke`, `browser-e2e`, `ocr-engine-smoke`.
- Run artifacts: source bundle ID `18339330015` (977,144 bytes); Windows Portable ID `18338610960` (44,572,272 bytes); source manifest ID `18338327661` (14,943 bytes). Expiry: 2027-01-30.
- Exact outer artifact SHA-256 digests: source `67d902ad7bea0fe849c78de3cd36c3d535e88f5ec580d8f0560654261a8af5ae`; Windows Portable `4f9a7522eea8f7ac7249598ee087033df51b05c43d12e5b35b2a9fa6385b5fa2`; standalone manifest `30e48f691b0333ac54de0e8ffba6b6c1d542186c138f9b65078fb9d1a439e091`.
- Inner handover validation: source ZIP 301 entries/CRC OK; source `MANIFEST.sha256` 287/287 verified with zero missing/mismatches. Windows Portable ZIP 1,521 entries/CRC OK; `SHA256SUMS.txt` 1,515/1,515 verified with zero missing/mismatches. `HoldingSmart.exe` is present (12,771,148 bytes). Standalone manifest is byte-identical to the source bundle manifest. Portable README contains no stale fixed run/commit IDs.
- Candidate169 audit hardening now covers malware-audit failure; contract create, metadata update, submit-for-approval, staged approval, status transition and archive; contract-template/workflow operations; and the commercial mutation module. Shared helper `write_audit_fail_closed` returns controlled HTTP 503 if required audit persistence fails, so the caller's transaction and idempotency reservation roll back. Regression tests cover create/update/submit/approval/archive and supplier creation. No database schema or migration changes were made.
- Local targeted validation on the working source snapshot: 67 passed; compileall succeeded; standards validator PASS (36 standards, 21 controls, 10 open decisions, 9 gates); requirements validator PASS (39 framework sections, 18 master requirements, 18 UAT scenarios, 29 candidate/PR records, 16 CI evidence records); source manifest verification PASS (287 files).
- Current PR #170 remains Draft/Open/Unmerged and targets `feature/candidate-168-clamav-network-live-smoke-2026-12-30`, not `main`. No merge has occurred; `main` remains untouched.
- The Windows Portable executable is a single-machine SQLite/loopback evaluation package only. It does not bundle ClamAV, Tesseract, Poppler or the separate OCR worker. It is not production/multi-company deployment. `GO-LIVE = NO-GO`; full-product progress remains `NOT CERTIFIED` pending approved weighted WBS and organizational acceptance.
- Adjacent contract submodules still need separate audit-transaction review: signatures, amendments, requests, obligations, assignments, document retention/extraction, document storage and supplier CSV import. Inspect external side effects and transaction boundaries before applying the helper.
- Remaining release gates: independent security review/pentest; approved retention/quarantine policy; SSO/MFA; TLS/KMS/secret rotation; backup/restore/DR; load/soak for 20+ companies and 500+ users; legal/commercial UAT and organizational sign-off.
- Dropbox Paper journal is revision 28. Binary CI #1801 packages are verified in the current handover folder; upload of those binaries to Dropbox is not confirmed.

---

---

---


# وضعیت جاری checkpoint — Candidate167 — 2026-12-29

- اسکن بدافزار ClamD INSTREAM به‌صورت fail-closed افزوده شد؛ production/staging بدون اسکنر سالم آپلود را با 503 متوقف می‌کنند و detection با 422 متوقف می‌شود.
- اسکن قبل از write intent/persist در upload تکی، exact duplicate preflight، batch، ورودی‌های استخراج‌شده از ZIP، DOCX generation و PDF generation اجرا می‌شود.
- audit رخدادهای malware-blocked و scanner-unavailable append-only است و فقط SHA-256، نام sanitized، اندازه و نتیجه را نگه می‌دارد؛ فایل آلوده ذخیره یا در vault نگهداری نمی‌شود.
- Compose یک ClamAV service خصوصی با port داخلی 3310 و volume دیتابیس signature اضافه کرده؛ port به host publish نشده است.
- آزمون ترکیبی 10 ماژول هدفمند: **131 passed، 3 skipped، 2 warnings**؛ collect-only تعداد **478 تست در 1.04 ثانیه** را شناسایی کرد. سه Skip به نبود arabic_reshaper و دو Warning به duplicate ZIP fixtures عمدی مربوط‌اند. Full pytest یکپارچه PASS اعلام نشده است.
- Requirement validator PASS: 38 framework sections، 18 requirements، 17 UAT، 28 candidate/PR records و 16 CI evidences. Standards PASS: 36 standards، 21 controls، 10 decisions و 9 gates. compileall/YAML/JSON PASS.
- تست fake daemon و API مسیرهای single/batch/archive/generator، malware FOUND، clean، error و unavailable را پوشش می‌دهد؛ این evidence معادل اجرای ClamAV engine واقعی، Docker runtime یا EICAR رسمی نیست.
- PostgreSQL16، Docker واقعی، PDF RTL واقعی، Browser E2E، OCR فارسی، Windows Portable/installer و UAT حقوقی هنوز روی Candidate167 اجرا نشده‌اند. هیچ migration/schema تغییر نکرد.
- Candidate167 local-only؛ branch/PR/exact-head CI ندارد و `main` دست‌نخورده است. `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED` تا baseline وزن‌دار مصوب.

---

# وضعیت جاری checkpoint — Candidate166 — 2026-12-27

- دو شاخه قبلی با شماره مشترک Candidate165 شناسایی شدند: OOXML package validation و PDF RTL dependency fail-closed. Candidate166 هر دو را در یک source tree بر پایه Candidate165-PDF-R2 ترکیب می‌کند؛ snapshotهای مستقل قبلی محفوظ‌اند.
- اعتبارسنجی OOXML DOCX/XLSX به `_detect_media_type` افزوده شد؛ ساختار اصلی، content type، رابطه داخلی officeDocument و XML root بررسی می‌شوند؛ ورودی‌های ناامن/تکراری/فعال یا با decompression افراطی رد می‌شوند.
- PDF RTL به‌صورت مستقل و fail-closed باقی مانده است؛ نبود arabic-reshaper یا python-bidi قبل از write intent و persist با HTTP 503 اعلام می‌شود.
- آزمون ترکیبی ۹ ماژول: 118 passed، 3 skipped، 2 warnings؛ 465 تست collect-only. Full pytest یکپارچه timeout شد و PASS نیست.
- Requirement/standards validators، compileall، JSON/YAML parsing و Manifest با 278 فایل PASS. Candidate166 هنوز local-only است و exact-head CI ندارد.
- ClamAV/quarantine، PDF RTL واقعی، PostgreSQL16، Docker، browser E2E، OCR فارسی، Windows Portable، UAT حقوقی/Office و load/soak باز هستند.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# وضعیت جاری checkpoint — Candidate164 (2026-12-27)

- مسیر PDF فارسی اکنون نبود dependencyهای `arabic-reshaper` و `python-bidi` را به‌عنوان سرویس در دسترس‌نبوده با HTTP 503 اعلام می‌کند؛ پیش از ایجاد write intent و persist سند متوقف می‌شود.
- `PdfTextShapingDependencyError` از خطاهای عمومی renderer جدا شده و تست regression عدم persist در حالت dependency-missing دارد.
- آزمون regression نبود dependency برابر 1 passed؛ آزمون‌های DOCX/غیر PDF برابر 17 passed؛ دو سناریوی PDF واقعی به‌علت نبود dependencyهای mandatory skip شدند. PDF دوصفحه‌ای و OCR انگلیسی زنده موفق شد؛ OCR تصویر فارسی به‌علت نبود shaping dependency skip شد.
- هر 450 تست collect‌شده در 11 گروه مستقل اجرا شدند: **439 passed، 11 skipped، صفر failure**. این پوشش گروهی معادل Full pytest پیوسته نیست؛ اجرای verbose یک‌پارچه در پنجره موجود تکمیل نشد.
- هیچ migration/schema تغییر نکرده است. Candidate164 local-only است؛ branch/PR/exact-head CI ندارد و `main` تغییر نکرده است. Binary ZIP تا تأیید upload در Dropbox ذخیره‌شده تلقی نمی‌شود.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED` تا تصویب WBS وزن‌دار.

---

## Candidate162 — بازیابی آزمون‌های shadow‌شده — 2026-12-27

- AST scan نشان داد چهار تابع آزمون با نام تکراری در دو فایل Python تعریف شده‌اند؛ تعریف‌های قبلی هنگام import بازنویسی می‌شدند و pytest آن‌ها را collect نمی‌کرد. سه سناریوی batch document و یک سناریوی PostgreSQL template/approval با نام‌های یکتا بازیابی شدند.
- برای پیشگیری، `tests/test_test_suite_integrity.py` اضافه شد تا نام‌های `test_*` را در scope ماژول و کلاس یکتا نگه دارد.
- اجرای سناریوی قدیمی batch یک فرض نادرست درباره ترتیب لیست اسناد را آشکار کرد؛ بررسی با set شناسه‌ها جایگزین شد، بدون آنکه ترتیب نتایج خود batch حذف شود.
- آزمون‌های محلی: 39 passed در تست‌های integrity، documents و migration policy. Traceability validator با 33 بخش، standards validator، compileall، JSON/YAML parsing موفق.
- PostgreSQL integration در محیط توسعه اجرا نشده است؛ فقط syntax-check شده است، زیرا `psycopg`/PostgreSQL محلی موجود نیست.
- Candidate162 local-only است؛ branch/PR/CI exact-head وجود ندارد و `main` دست‌نخورده است. `GO-LIVE = NO-GO`; progress کلی `NOT CERTIFIED`.

---

## Candidate160 — preflight فایل Secret میزبان — 2026-12-27

- به‌دنبال نقص Candidate158، ابزار `scripts/validate_ocr_worker_secret.py` اضافه شد تا پیش از Compose مالکیت، گروه، mode، نوع فایل، مسیر بدون symlink، parent امن، اندازه، UTF-8 و نبود whitespace/control character را fail-closed بررسی کند.
- ابزار فایل را با `O_NOFOLLOW|O_NONBLOCK` می‌گشاید، تغییر مشخصات descriptor در مدت خواندن را بررسی می‌کند و token را در خروجی افشا نمی‌کند.
- Linux CI و README به این preflight متصل شدند.
- آزمون Candidate160+CLI/Compose برابر **53 passed**؛ OCR/extraction برابر **17 passed**؛ signature برابر **9 passed**؛ commercial برابر **26 passed**؛ جمع پایان‌تمیز **105 passed**. اجرای tests/contracts و tests/workflow پس از چاپ summary در timeout فرایند متوقف شد و به‌عنوان clean pass ثبت نمی‌شود.
- Candidate159 rev2 در Dropbox Paper revision 28 ثبت شده و اشاره به migration 048 دارد؛ اما باینری و سورس migration متناظر در Dropbox/Library/container فعال پیدا نشد. Candidate160 بر پایه Candidate158 موجود ادامه یافته و جایگزین یا بازسازی Candidate159 rev2 نیست.
- مبنای بازیابی: Candidate149 CI #1749 / HEAD `bb10a6aa69298372573e50f620134c2e968045c9`; Candidate158 source local موجود بود و این تغییر روی آن اعمال شد. وضعیت Candidate150–156 به‌صورت byte-for-byte بازسازی نشده است.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED`.

## Candidate159 — preflight فایل Secret میزبان — 2026-12-27

- به‌دنبال نقص Candidate158، ابزار `scripts/validate_ocr_worker_secret.py` اضافه شد تا پیش از Compose مالکیت، گروه، mode، نوع فایل، مسیر بدون symlink، parent امن، اندازه، UTF-8 و نبود whitespace/control character را fail-closed بررسی کند.
- ابزار فایل را با `O_NOFOLLOW|O_NONBLOCK` می‌گشاید، تغییر مشخصات descriptor در مدت خواندن را بررسی می‌کند و token را در خروجی افشا نمی‌کند.
- Linux CI و README به این preflight متصل شدند.
- تست مستقل: `tests/test_validate_ocr_worker_secret.py` برابر **14 passed**. تست‌های پیشین CLI/Compose Candidate158 برابر **39 passed**. اجرای وسیع‌تر timeout شد و به‌عنوان Full pytest شمرده نمی‌شود.
- Candidate159 هنوز local-only است؛ Docker/Compose، PostgreSQL16، Browser E2E، OCR واقعی و Windows Portable روی همین نسخه اجرا نشده‌اند. GitHub branch/PR/exact-head CI وجود ندارد؛ main تغییر نکرده است.
- مبنای بازیابی: Candidate149 CI #1749 / HEAD `bb10a6aa69298372573e50f620134c2e968045c9`; Candidate158 source local موجود بود و این تغییر روی آن اعمال شد. وضعیت Candidate150–156 به‌صورت byte-for-byte بازسازی نشده است.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED`.

# وضعیت جاری checkpoint — Candidate158 (2026-12-27)

- اصلاح مالکیت secret فایل‌محور: Compose برای `file` source از bind mount استفاده می‌کند و `uid/gid/mode` را remap نمی‌کند؛ source host باید uid/gid=`10001:10001` و mode=`0400` داشته باشد. پیکربندی گمراه‌کننده حذف و preflight `stat` در Linux CI افزوده شد.
- CLI اکنون فایل را با `O_NONBLOCK` باز و regular بودن، مالکیت UID مؤثر و mode دقیق را بررسی می‌کند؛ FIFO و مالکیت نامنطبق با آزمون منفی رد می‌شوند.
- تست‌ها: CLI/Compose 39 passed؛ OCR/extraction 17 passed؛ مجموع مشخص 56 passed. اجرای مجموعه گسترده‌تر به timeout رسید؛ نتیجه آن PASS نیست.
- Docker runtime، PostgreSQL16، full pytest، browser E2E، OCR واقعی حقوقی و Windows Portable هم‌HEAD Candidate158 اجرا نشده‌اند.
- Candidate158 local-only است؛ branch/PR/exact-head CI ندارد. `main` تغییر نکرده؛ Candidate149 PR #168 / CI #1749 آخرین مرجع CI دقیق است.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED`.

---

# وضعیت جاری checkpoint — Candidate157 (2026-12-27)

## مبنای بازیابی و تغییرهای محلی
- بسته Candidate156 در مسیر تحویل Dropbox پیدا نشد؛ Candidate149 source bundle از GitHub Actions run #1749 با artifact ID `17928619792` بازیابی شد. مبنای candidate محلی HEAD `bb10a6aa69298372573e50f620134c2e968045c9` است. این بازیابی، Candidate150–156 را به‌صورت patch history قابل اثبات بازسازی نمی‌کند.
- Candidate157 رفتار auth 401، access denial 403 و lease stale 409 را از هم جدا می‌کند؛ stale در polling با backoff دوباره امتحان می‌شود و در یک‌باراجرا کد خروج 4 دارد. نشست فایل‌محور در POSIX باید regular/no-symlink، 1..4096 bytes و mode=0400 باشد.
- پروفایل Docker OCR جداگانه با non-root UID 10001، read-only root، tmpfs 256 MiB با noexec/nosuid/1777، drop all capabilities، no-new-privileges، pids=64، memory=1 GiB و CPU=1 اضافه شده است. Runtime validator علاوه بر mount/cgroup، نوشتن واقعی در tmpfs را probe می‌کند.
- آزمون‌های محلی جداگانه: 57 OCR/worker/Compose/extraction/contract archive؛ 26 commercial؛ 29 workflow؛ 34 dashboard/async UI. مجموع 146 پاس در چهار گروه مستقل. compileall، traceability و standards validators و YAML parsing موفق.
- Full pytest محلی به علت نبود `psycopg` اجرا نشده است. Docker CLI در محیط توسعه حاضر نیست؛ Docker build و runtime واقعی Candidate157 اثبات نشده‌اند. اجرای validator روی محیط توسعه فعلی به‌صورت مورد انتظار FAIL شد چون UID/rootfs/capabilities/tmpfs آن با container سخت‌شده یکسان نیست.
- Candidate157 local-only است؛ branch، PR و exact-head CI ندارد. `main` تغییر نکرده و Candidate149 PR #168 / run #1749 آخرین مبنای CI معتبر است. بسته Windows Portable جدید Candidate157 وجود ندارد.

## گام بعد
- تکمیل review، بازسازی patchهای قبلی فقط از diff واقعی، ساخت manifest و Source ZIP، سپس انتقال کامل به branch مستقل و اجرای exact-head CI روی همان HEAD. تا آن زمان از ایجاد PR ناقص، ادعای Docker runtime و Go-Live خودداری شود.
- گیت‌های سازمانی شامل PostgreSQL 16 و browser E2E روی exact head، OCR واقعی و UAT حقوقی فارسی، malware scanning/quarantine، secret manager/rotation، SSO/MFA/TLS/KMS، SBOM/signing، WORM audit، backup/restore/DR، load/soak برای 20+ شرکت و 500+ کاربر و تأیید مالکان باز هستند.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# وضعیت به‌روز checkpoint — Candidate 116 (2026-12-17)

## آخرین وضعیت تأییدشده

- مبنای سورس: Candidate 115، commit 3f08e5b1c41abb70b6b085063e698c0065b2e36c و CI run #1204.
- نقص اصلاح‌شده: پس از ایجاد نسخه جدید قرارداد، دفتر اسناد، سوابق امضا و پنل آمادگی بایگانی تازه نمی‌شدند و ممکن بود وضعیت نسخه قبلی را نشان دهند؛ گیت سرور و دیتابیس از بایگانی نادرست جلوگیری می‌کردند.
- پیاده‌سازی Candidate 116: همگام‌سازی شناسه شرکت/قرارداد در فرم‌های گردش، اسناد و امضا و refresh یکپارچه قراردادها، نسخه‌ها، اسناد، شواهد امضا و archive readiness.
- آزمون‌های افزوده: SQLite/API، Node UI و PostgreSQL 16 برای چرخه نسخه ۱ و ۲ و رد مدرک/بررسی نسخه قدیمی.
- آزمون‌های محلی هدفمند: ۷۲ موفق؛ compileall و دو بررسی نحوی JavaScript موفق. PostgreSQL در محیط محلی به‌دلیل نبود psycopg اجرا نشد؛ suite گسترده محلی هم به‌عنوان pass ثبت نشده است.
- GitHub: شاخه feature/candidate-116-version-pinned-signature-archive-2026-12-17، head 84b5da1142730c5717222a2f1741788d8b7e7714، Draft PR #129 با base روی Candidate 115.
- CI تأییدشده: run #1212 با چهار job موفق؛ Linux و Windows هرکدام ۲۷۰ passed، ۵۵ skipped و ۱ warning؛ Chromium دو سناریوی موفق؛ PostgreSQL 16 integration موفق. Docker image build، Docker Compose PostgreSQL smoke، build و external smoke بسته Windows نیز موفق.
- یکپارچگی: manifest با ۱۸۰ فایل تأیید شد؛ Source ZIP با ۱۹۳ ورودی، و پس از استخراج manifest دوباره تأیید شد.
- هشدارهای باقی‌مانده: Starlette/httpx deprecation، Node.js punycode/url.parse و Node 20 action deprecation، و PyInstaller hidden import psycopg_binary._uuid؛ build و smoke ویندوز با وجود هشدار موفق بودند.
- Artifactهای نهایی Source bundle، Source manifest و Windows portable با run #1212 در Dropbox ذخیره و اندازه‌ها تأیید شدند.
- مرز انتشار: PR #129 هنوز Draft و unmerged است. بررسی کد، ارزیابی امنیت مستقل، UAT، تست بار/دوام ۵۰۰+ کاربر و ۲۰+ شرکت، backup/restore/DR و آمادگی عملیات همچنان باز هستند؛ Go-Live مجاز نیست.

---

# Holding Smart Project v0.9.1 — وضعیت مرجع پروژه

تاریخ بازبینی جاری: 2026-12-10

## وضعیت جاری و مرجع کد

- مخزن: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- شاخه canonical: `main`.
- commit جاری روی `main`: `6b65e8d32b224e179c0ff2ba7ef6d497f626a8fa` (PR #51 ادغام شد). اجرای post-merge CI #647 بلافاصله پس از merge در صف قرار گرفت.
- CI baseline: [run #638](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/48570328178) — موفق در test، PostgreSQL 16 integration و Windows portable.
- PR #51 تست رقابت انتقال انبار را اضافه کرد و با commit `6b65e8d32b224e179c0ff2ba7ef6d497f626a8fa` در main ادغام شد؛ CI run #645 روی PR head در هر سه job test، PostgreSQL 16 و Windows smoke موفق بود. اجرای پس از ادغام [run #647](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/48588832087) هنگام ثبت این سند در صف بود.
- Artifactها: source bundle `16415304573`، source manifest `16415848841`، Windows portable `16415534432`.
- سورس بازیابی‌شده: 119/119 فایل Manifest با SHA-256 معتبر. `compileall`، دو بررسی نحوی JavaScript و `tests/test_commercial.py` با 13 تست موفق در محیط محلی اجرا شدند.
- CI PostgreSQL 16 مسیر انتقال انبار، منع دسترسی بین شرکت‌ها، کمبود موجودی، مانده‌های پس از انتقال، forced RLS و guardهای پایگاه داده را بررسی کرده است.
- بستهٔ تحویل محلی MAIN #638 شامل سورس، Manifest، Windows Portable و ابزار کنترل Migration ساخته و ZIP آن بررسی شد. **Artifactهای باینری MAIN #638 هنوز در Dropbox ذخیره نشده‌اند.** ابزار Forward-Port نسخه 0.1.0 قبلاً در Dropbox ذخیره و read-back آن تأیید شده است.
- PR مستنداتی #50 در شاخه `docs/align-warehouse-transfer-validation-evidence-2026-12-10` قرار دارد و فقط مستندات را تغییر می‌دهد. CI run #646 در هر سه job موفق است؛ PR در انتظار تکمیل بازبینی مجدد Codex است. وضعیت جاری در صفحه [PR #50](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/50) قابل مشاهده است.
- محدودیت محلی: اجرای کامل pytest در این محیط به دلیل نبود `psycopg` در مرحله collection متوقف شد و نصب وابستگی به دلیل قطع شبکه ممکن نبود. مرجع PostgreSQL 16، CI موفق #638 است.
- **وضعیت بهره‌برداری:** نسخه توسعه/pre-pilot است و برای داده محرمانه یا استقرار تولیدی تأیید نشده است.

## گیت‌های باز قبل از Go-Live

- آزمون اختصاصی رقابت هم‌زمان انتقال/مرجوعی/تغییر کیفیت و رفتار deadlock/serialization.
- آزمون بار، soak و کارایی متناسب با بیش از 500 کاربر.
- تکمیل SSO/MFA، بازیابی حساب، TLS/reverse proxy، مدیریت اسرار و pooling.
- نگهداری مستقل WORM و anchor بیرونی برای ممیزی.
- backup رمزنگاری‌شدهٔ off-site، escrow/rotation کلید و DR/restore drill.
- pentest و بازبینی امنیت مستقل، آزمون وابستگی‌ها و browser E2E.
- UAT، runbook عملیاتی، پایش/هشدار و تمرین نصب/استقرار واقعی.
- در صورت نیاز عملیاتی: رهگیری batch/serial/expiry، تأیید/لغو انتقال، موجودی در راه، دریافت جزئی مقصد، مصرف/صدور، تعدیل، انبارگردانی و ارزش‌گذاری.

## سابقهٔ baseline در 2026-12-08 (تاریخی؛ وضعیت جاری در بخش بالا آمده است)

- مخزن: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- شاخه مرجع فعلی: `main`
- آخرین commit سورس برنامه که CI کامل آن را تأیید کرده: `bcd7641df2599b519567812316e9d578a46e7210` (PR #12 پس از آن فقط مستندات را اصلاح کرد و با commit ادغام `6bb99d08db81dae8a15af2100303f99c6e866c7e` روی `main` نشست).
- ادغام PR #11 (زنجیره صحت ممیزی): `cf391a8a8d7ad1b2d4258d5ce41cfb478d77d5e2` — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/11
- CI روی سورس برنامه `bcd7641`: اجرا #47908218230 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47908218230؛ CI پس از ادغام مستنداتی PR #12 روی commit `6bb99d0`: اجرا #47913830710 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47913830710 (هر سه job موفق).
- نتیجه CI: **موفق در هر سه گروه Linux/SQLite/Docker، Windows smoke/portable و PostgreSQL 16 integration**.
- وضعیت branch protection در آخرین بررسی: `main` هنوز محافظت‌شده نیست و required checks اجباری نشده‌اند.

این سند مرجع فعلی را مشخص می‌کند. گزارش‌ها و checkpointهای تاریخی قدیمی‌تر، مبنای تشخیص وضعیت فعلی نیستند.


## شواهد آزمون و بسته‌بندی

### CI روی commit bcd7641

- Linux/SQLite: **52 passed, 5 skipped, 1 warning**.
- Windows/SQLite: **52 passed, 5 skipped, 1 warning**.
- PostgreSQL 16 integration: موفق؛ آزمون‌های یکپارچه‌سازی و مسیر backup/restore رمزنگاری‌شده اجرا شدند.
- Docker Compose: startup/health smoke موفق؛ هویت اتصال runtime API برابر `holding_app` بود.
- Windows portable: فایل اجرایی روی runner ویندوز اجرا شد و health احرازشده، داشبورد HTML، مسیرهای API و پایگاه SQLite بررسی شدند.
- Manifest سورس: **67/67 فایل** بدون فایل مفقود یا مغایرت هش.
- Manifest بسته Windows: **969/969 فایل** بدون فایل مفقود یا مغایرت هش.
- ZIPها از نظر ساختار و CRC بررسی شدند.

### آزمون مستقل محلی

- مجموعه آزمون SQLite توسعه، با کنارگذاشتن ماژول مخصوص PostgreSQL: **52 passed, 0 skipped, 0 failed**.
- برنامه با Uvicorn روی `127.0.0.1:8000` اجرا شد؛ `/health` و داشبورد RTL پاسخ HTTP 200 دادند.
- در یک پایگاه SQLite مجزا، ورود مدیر HTTP 200، ثبت قرارداد HTTP 201 و ثبت تأمین‌کننده HTTP 201 را بازگرداند.
- دو رویداد ممیزی `contract.created` و `supplier.created` ثبت و زنجیره آن‌ها از نظر داخلی معتبر تشخیص داده شد.
- پاسخ integrity در این smoke دارای `coverage=complete` و `chain_valid=true` بود، اما `anchored=false` و `valid=false` ماند؛ این نتیجه در نبود checkpoint مستقل بیرونی، مطابق سیاست fail-closed مورد انتظار است.
- این آزمون‌ها روی محیط ایزوله انجام شده‌اند؛ نصب و اجرای واقعی روی رایانه یا زیرساخت کاربر هنوز تأیید نشده است.

## artifactها و هش‌های تحویل از CI #47908218230

| Artifact | شناسه | انقضا |
|---|---:|---|
| holding-smart-windows-portable | 16099782585 | 2027-01-06 |
| holding-smart-source-bundle | 16099266890 | 2027-01-06 |
| holding-smart-source-manifest | 16100010457 | 2027-01-06 |

SHA-256 فایل‌های ZIP استخراج‌شده و بررسی‌شده:

- سورس: `c61587545c3d6129b9f039077b9ebd4a4b7a8646dfd0af7d033fad8b29e4e27d`
- برنامه قابل‌حمل Windows: `4c210ea3542dcc72d7dc3a1109aa69849492628cc4716f5ddbe7e679774dbfbe`
- بسته نهایی یکپارچه محلی: `d60c61209bfb93596bce8d23d78ade2a4c30dd71c8c091ba4cadd7b2b0d88f0d`

بسته نهایی یکپارچه شامل Windows portable، سورس، manifestها، راهنمای Windows، گزارش تحویل و گزارش smoke محلی است. SHA-256 manifest سطح بسته نیز تمام 7 ورودی را تأیید کرده است.

## قابلیت‌های پیاده‌سازی‌شده

### قراردادها
- ثبت و فهرست قرارداد با شماره یکتای شرکتی، الگوهای رسمی/شخصی و ایجاد قرارداد از الگو.
- نسخه‌بندی قرارداد و نمایش تاریخچه نسخه‌ها.
- گردش تأیید ترتیبی حقوقی، مالی و مدیر ارشد؛ رد، بازگشت به پیش‌نویس و الزام نسخه جدید برای ارسال مجدد.
- ممنوعیت خودتأییدی ایجادکننده و الزام حساب‌های مجزا برای مراحل تأیید یک نسخه.
- بایگانی فقط پس از تأیید نسخه جاری؛ قفل نسخه پس از بایگانی.

### امور بازرگانی
- ثبت تأمین‌کنندگان، ایجاد استعلام، دعوت تأمین‌کننده و ثبت/مقایسه پیشنهادها.
- انتخاب یک‌باره پیشنهاد برنده و ایجاد پیش‌نویس سفارش خرید به‌صورت اتمیک.
- سفارش خرید ردیف‌دار با کنترل تطبیق مبلغ ردیف‌ها با پیشنهاد منبع پیش از صدور.
- ثبت رسید جزئی/کامل با تخصیص مقدار به ردیف سفارش و کنترل تجمعی مقدار دریافتی.
- ثبت مرجوعی با تخصیص به ردیف رسید و کنترل مقدار مرجوعی تجمعی.
- دفتر سفارش با مقادیر سفارش‌شده، دریافت‌شده، مرجوعی و مانده دریافت.

### انبار پایه و داشبورد
- دفتر انبار شرکتی، کد یکتا و انبار پیش‌فرض؛ الزام انتخاب انبار فعال متعلق به همان شرکت هنگام ثبت رسید جدید.
- نمای موجودی مشتق‌شده از رسیدها منهای مرجوعی‌ها به تفکیک ردیف سفارش.
- داشبورد فارسی RTL و واکنش‌گرا برای قرارداد، الگو، تأمین‌کننده، استعلام، سفارش، رسید، مرجوعی، انبار و ممیزی.
- انتخاب شرکت از عضویت‌های واقعی کاربر و همگام‌سازی فرم‌ها و شمارنده‌ها با شرکت فعال.

### امنیت، اسناد و ممیزی
- احراز هویت گذرواژه با PBKDF2-HMAC-SHA256، نشست Bearer تصادفی و ابطال نشست.
- نقش‌های پایه `user`، `specialist`، `manager` و `senior_manager` و کنترل دسترسی مبتنی بر شرکت.
- محدودسازی پایدار تلاش ورود با پاسخ عمومی برای جلوگیری از افشای وجود حساب و شناسه‌های HMAC‌شده.
- PostgreSQL 16 با نقش‌های جدا برای bootstrap، migration، lookup احراز هویت، provision و runtime app؛ RLS اجباری برای جداول حفاظت‌شده.
- ذخیره رمزنگاری‌شده پیوست قرارداد، SHA-256، فهرست و دانلود مجاز.
- رویدادهای ممیزی و زنجیره SHA-256 مجزا برای هر شرکت؛ پوشش شناسه ردیف و زمان UTC، راستی‌آزمایی صفحه‌ای با سقف 256 رویداد و اعتبارسنجی checkpoint مستقل.
- تهیه backup سفارشی PostgreSQL با رمزنگاری AES-256-GCM و restore محافظت‌شده با backup ایمنی پیش از جایگزینی.

## مرز نسخه تحویلی

### اجرای محلی Windows
بسته portable از SQLite و loopback استفاده می‌کند و برای اجرای تک‌دستگاهی توسعه/نمایش است. نصب‌کننده MSI، Windows service، امضای کد، TLS، SSO/MFA یا استقرار چندکاربره PostgreSQL نیست و برای داده محرمانه سازمانی تأیید نشده است.

روش اجرا پس از استخراج کامل ZIP:
```powershell
.\Provision-First-User.ps1
.\Start-HoldingSmart.ps1
```
سپس `http://127.0.0.1:8000/` را باز کنید. گذرواژه مدیر اولیه به‌صورت تعاملی تنظیم می‌شود؛ آن را در آرگومان command line قرار ندهید.

### موارد الزامی پیش از تولید عملیاتی

1. اعمال حفاظت شاخه `main` با PR review و required checks برای Linux، PostgreSQL و Windows.
2. استقرار PostgreSQL در زیرساخت واقعی سازمان، تنظیم TLS/reverse proxy، مدیریت اسرار و pooling.
3. اتصال SSO/MFA، بازیابی حساب، سیاست‌های تفویض و جداسازی دقیق مجوزهای حقوقی/مالی/اجرایی.
4. ذخیره مستقل WORM/off-site رخدادهای ممیزی و برنامه زمان‌بندی‌شده برای export، retention و replay checkpointهای head زنجیره.
5. زمان‌بندی backup رمزنگاری‌شده خارج از سایت، escrow/rotation کلیدها و تمرین‌های دوره‌ای disaster recovery.
6. بازبینی امنیتی مستقل، آزمون نفوذ، بررسی وابستگی‌ها و آزمون E2E مرورگر.
7. آزمون بار واقعی برای بیش از 500 کاربر.
8. سرویس/نصب‌کننده Windows، امضای کد و کنترل ACL میزبان در صورت نیاز به نصب بومی Windows.
9. تکمیل انبارداری در صورت نیاز عملیاتی: SKU، تبدیل واحد، سری/بچ، بازرسی، حواله، انتقال، تعدیل، انبارگردانی و ارزش‌گذاری.

**نتیجه:** نسخه سورس و بسته portable قابل اجرا و در محیط‌های CI/آزمون ایزوله بررسی شده‌اند. مسیر PostgreSQL و Compose نیز در CI آزمون شده است. این شواهد جایگزین استقرار در زیرساخت کاربر یا تأییدیه امنیتی/عملیاتی تولید نیستند.
## Checkpoint — PR #52: Contract archive readiness and SQLite date adapter — 2026-12-10

### Source baseline
- The feature branch `feature/contract-archive-readiness-0.1.0` is based on canonical main commit `a2fb5b65ca4ad60658e05fbbd732546540aefddf`.
- Pull request #52 is open and targets `main`: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/52
- The feature has not been merged. Main remains unchanged.

### Implemented in the branch
- Added manager-authorized, company-scoped `GET /api/contracts/{contract_id}/archive-readiness?company_id=...`.
- The API reports approval/version/archive blockers, current-version signature evidence and latest independent review decisions.
- Added RTL workspace UI for readiness, explicit blocker display, and a guarded archive action. The client re-checks immediately before posting; the existing server transition and database trigger remain authoritative.
- Added tests for draft, missing evidence, pending/rejected/accepted signature review, reviewer separation, insufficient role, cross-company access and already-archived state.
- Added the SQLite ISO date parameter fix for the contract expiry-watch query and a regression test. PostgreSQL retains native date parameters.
- Updated inventory/release documentation to distinguish migrations 026–031 already shipped in main from remaining inventory capabilities.
- Added `docs/CONTRACT_ARCHIVE_READINESS.md`, including API fields, blocker codes and legal/security boundaries.

### Local verification before CI
- `tests/test_contract_signatures.py` and `tests/test_contracts.py`: **14 passed** with `-W error::DeprecationWarning`.
- `python -m compileall -q app migrations tests`: passed.
- `node --check app/static/app.js` and `node --check app/static/contract_assignments.js`: passed.
- PostgreSQL-specific tests were not run locally. CI on PR #52, especially PostgreSQL 16 and Windows smoke, remains a mandatory gate. The wider non-PostgreSQL split run was previously green (128 passed, 1 skipped), but a repeat aggregate execution in this checkpoint session exceeded the local command time limit.

### Release boundaries still open
- CI/review for PR #52 and any required corrections.
- Additional concurrency coverage for receiving, return and quality-disposition operations; transfer-vs-transfer concurrency is already covered by merged PR #51.
- Representative load/soak testing for 500+ users, independent security review and penetration testing, browser E2E and UAT.
- SSO/MFA and recovery integration, independent WORM/off-site audit retention, backup key rotation/escrow and disaster-recovery drills.
- Serial/lot/batch/expiry tracking, issue/consumption, adjustments, stocktaking, reservations and valuation remain future inventory work.
- Passing CI is not production approval; the product remains development/pre-pilot until deployment and business acceptance gates pass.


## Candidate 032 — harden direct database archive writes — 2026-12-11

### Source baseline and scope
- Based on main commit `844db623be896fc878f6b6f5a9897ae9a7664517`; scope is limited to the contract archive gate.

### Finding and implementation
- The database archive guard previously checked signature evidence and independent review but did not reassert `status='approved'` and `approved_version=current_version` in the same archive-state update.
- SQLite now enforces this invariant with `trg_contracts_archive_approval_gate`; PostgreSQL migration `032_contract_archive_approval_gate.sql` applies the matching guard.
- Direct-SQL regression tests verify the archive is rejected and the failed transaction preserves the approved/active state.

### Files changed
- `app/contract_signatures.py`
- `migrations/versions/032_contract_archive_approval_gate.sql`
- `tests/test_contracts.py`
- `tests/test_postgres_integration.py`
- `docs/CONTRACT_ARCHIVE_READINESS.md`
- `docs/PROJECT_CHECKPOINT.md`

### Local verification
- Grouped local tests: **145 passed, 1 skipped** (the skip requires a configured PostgreSQL DATABASE_URL).
- `python -m compileall -q app migrations tests` and the focused direct-SQL archive regression passed.
- PostgreSQL 16 is not available in the local test environment; PostgreSQL integration and full platform CI remain required before merge.

## Candidate 033 — bounded contract catalog pagination — 2026-12-11

### Source baseline and finding
- Based on the post-merge `main` commit `06cd8501fd1aac74ed6e5918cc459a28a3bf4646` (PR #57).
- `GET /api/contracts` returned the complete company catalogue without a row bound. The contracts dashboard, obligation contract selector, metrics panel and RFQ contract selector all consumed the unbounded response. This created avoidable memory/response growth as each company catalogue expanded.

### Implementation
- Added bounded `limit`/`offset` parameters: limit defaults to 250 and is constrained to 1..1000; offset defaults to 0 and is constrained to 0..1,000,000.
- Preserved the existing JSON array response and added `X-Total-Count`, `X-Page-Limit`, `X-Page-Offset` and `X-Has-More` headers.
- Count and page queries share the exact same company, lifecycle status, archive status, contract type and search filters.
- Added `requestAllContracts` to the dashboard. It follows pagination headers, preserves the bearer token and filters, stops on a non-progressing page, and limits unified UI loading to 10,000 rows.
- Updated contract list, contract obligation selector, overview metrics and RFQ contract selector to use the page-aware loader.

### Files changed
- `app/main.py`
- `app/static/app.js`
- `tests/test_contracts.py`
- `tests/test_dashboard.py`
- `tests/test_postgres_integration.py`
- `docs/PROJECT_CHECKPOINT.md`
- `docs/SECURITY_AND_RELEASE_GATES.md`

### Local verification
- `PYTHONPATH=. python -m pytest -q tests/test_contracts.py tests/test_dashboard.py tests/test_contract_master_data.py`: **29 passed**.
- `python -m compileall -q app migrations tests`: passed.
- `node --check app/static/app.js`: passed.
- The PostgreSQL-specific test is added but could not be run locally in this workspace; PostgreSQL 16 CI is required before merge.

### Release status
- PR #58 was squash-merged as `2c928425092d101eb7d7aa698f90dc744de59b28`. PR CI #723 and post-merge main CI #724 completed successfully on Linux, PostgreSQL 16 and Windows; post-merge artifacts and their 121/121 source plus 1,510/1,510 Windows SHA manifests were verified.


## Candidate 034 — bounded commercial catalogs — 2026-12-11

### Main baseline and finding
- Based on verified main commit `2c928425092d101eb7d7aa698f90dc744de59b28`; post-merge CI #724 (`48650411752`) completed successfully on Linux, PostgreSQL 16 and Windows.
- Supplier, RFQ and purchase-order lists returned all company rows in one response. Their dashboard/register consumers and the supplier lifecycle editor loaded the full response, while stock transfer lists were already bounded separately.

### Implementation in candidate branch
- Add `limit` default 250 (1..1000) and `offset` (0..1,000,000) to `GET /api/commercial/suppliers`, `GET /api/commercial/rfqs` and `GET /api/commercial/purchase-orders`.
- Preserve current JSON array shape. Add `X-Total-Count`, `X-Page-Limit`, `X-Page-Offset` and `X-Has-More` headers.
- Use company-scoped count queries and matching company-scoped page queries; retain stable ordering and current RFQ/PO enrichment fields.
- Add shared `requestAllCommercial` UI loader and update supplier list/editor, supplier and RFQ selectors, RFQ register, purchase-order register and overview metrics to follow all pages. Preserve the existing authorization token path and cap unified loading at 10,000 rows.
- Add SQLite, dashboard JavaScript and PostgreSQL 16 integration pagination tests for all three catalogs, including response metadata and cross-company access checks.

### Files changed
- `app/commercial.py`
- `app/static/app.js`
- `app/static/supplier-lifecycle.js`
- `tests/test_commercial.py`
- `tests/test_dashboard.py`
- `tests/test_postgres_integration.py`
- `docs/PROJECT_CHECKPOINT.md`
- `docs/SECURITY_AND_RELEASE_GATES.md`

### Release status
- PR #59 was squash-merged as `2e6ae122448d22abf3366f543f5c2de777671835`. PR CI #744 (`48652886992`) and post-merge main CI #745 (`48653609916`) both completed successfully on Linux, PostgreSQL 16 and Windows; source/portable manifests were verified at 121/121 and 1,510/1,510 files.


## Candidate 035 — bounded stock item catalogue — 2026-12-11

### Verified main baseline and finding
- Based on main commit `2e6ae122448d22abf3366f543f5c2de777671835`; post-merge CI #745 (`48653609916`) passed Linux, PostgreSQL 16 and Windows.
- `GET /api/commercial/stock-items` returned the complete company catalogue without a row bound. Stock catalog, purchase-order item selector and stock-transfer selectors loaded the full response, including the inactive catalogue view.

### Implementation in candidate branch
- Add `limit` default 250 (1..1000) and `offset` (0..1,000,000) with the existing JSON array shape and page metadata headers.
- Keep company scope and `active_only` filter identical in count and page queries; retain stable `sku,id` ordering and joined base-unit fields.
- Extend `requestAllCommercial` to preserve optional query filters across pages. Update stock catalog, transfer selector, and purchase-order item selector to use the page-aware loader.
- Keep the current inventory aggregate endpoint unchanged. It merges receipt/return balances with posted stock transfers in Python; adding response-only pagination would recompute the full aggregate on every page request. A later inventory pagination phase must move the aggregation/key selection into SQL before paging.
- Add SQLite and PostgreSQL 16 catalogue paging coverage, including inactive items, invalid limits/offsets and company-bound queries; extend the Node helper test for query-filter preservation.

### Files changed
- `app/commercial.py`
- `app/static/app.js`
- `tests/test_commercial.py`
- `tests/test_dashboard.py`
- `tests/test_postgres_integration.py`
- `docs/PROJECT_CHECKPOINT.md`
- `docs/SECURITY_AND_RELEASE_GATES.md`

### Release status
- Candidate only; a PR and CI are still required. No local test result is claimed for this branch. Do not merge until Linux, PostgreSQL 16 and Windows checks pass on the final PR head.


## Candidate 036 — SQL-level aggregation and pagination for warehouse inventory — 2026-12-11

### Verified baseline and finding
- Based on latest verified main commit `fe936e0afe8f52e7a644cd56cdc143dfce26810d`; PR #63 and post-merge CI #775 passed on Linux, PostgreSQL 16 and Windows.
- `GET /api/commercial/inventory` merged receipt/return aggregates with posted stock-transfer movements in Python and returned the entire company result. Response-only paging would either repeat the full aggregation for every page or page the two inputs separately and produce incorrect stock balances.

### Implementation in candidate branch
- Move both receipt/return quality buckets and posted transfer in/out sums into SQL CTEs.
- Combine receipt groups and transfer groups with `UNION ALL`, then aggregate by a stable inventory row key: company warehouse, stock item (or purchase-order item ID for legacy/freeform lines), SKU/item number and unit metadata.
- Apply `LIMIT/OFFSET` only after that final merged aggregation; return count and page rows from a single SQL statement so an out-of-range empty page still reports the correct total under the same query snapshot.
- Preserve the existing JSON array shape and add `X-Total-Count`, `X-Page-Limit`, `X-Page-Offset`, and `X-Has-More` headers. Defaults: limit 250, valid 1..1000; offset 0..1,000,000.
- Keep `_warehouse_inventory_rows` unpaged for transfer-creation balance enforcement. Only the read API uses the page-returning helper; source-balance checks must still use all rows.
- Switch the dashboard inventory table to `requestAllCommercial` so all pages are assembled for its current full-register view.

### Tests added
- SQLite test: full result equals concatenated one-row pages after receipt, return and transfer; checks empty offset metadata, warehouse filter and invalid bounds.
- PostgreSQL 16 integration test: authenticated tenant-scoped pages include source/destination warehouses after simultaneous transfers; checks total/page headers, empty out-of-range page, warehouse filter and invalid bounds.
- Dashboard regression ensures inventory consumer uses the shared page-aware loader.

### Candidate status
- Branch: `feat/sql-paginate-aggregate-inventory-2026-12-11`.
- This candidate is not yet a PR or part of main. No new test result is claimed until the candidate CI completes.
- Preserve the full unpaged helper for transactional stock-availability decisions; do not use page-limited inventory results in transfer guards.

### Release gates
- Verify Linux pytest, PostgreSQL 16 RLS/aggregate integration and Windows smoke on the PR head.
- Inspect page concatenation and no-stock/out-of-range behavior, then merge only after all jobs pass.
- Rebuild current-main source/manifest/portable artifacts after merge; Dropbox binary upload remains a separate uncompleted step.


## Current verified checkpoint — 2026-12-11 (supersedes the earlier 2026-12-10 header)

### Canonical source and merged work
- Repository: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- Canonical branch: `main`.
- Current main commit at this checkpoint: `33dcf49fff1415d00f49925ca7b06584e85b8ba1`; tree SHA: `d2b9ac2e08838a42097e763bee50c98d322bec36`.
- PR #65, `test(contracts): cover archive gate across all signature evidence`, was squash-merged at 2026-12-11T08:14:37Z. Merge commit: `33dcf49fff1415d00f49925ca7b06584e85b8ba1`.
- Product implementation and database migrations were not changed by PR #65; the only changed file was `tests/test_contract_signatures.py`.

### New archive-gate regression evidence
- Added `test_archive_requires_latest_independent_review_for_every_signature_evidence_item`.
- The test registers two distinct signed-copy files as separate signature evidence items.
- It verifies that one pending evidence review blocks archive even when another evidence item is accepted.
- It verifies that a newer independent rejection supersedes an earlier acceptance and closes the archive gate again.
- It verifies that the gate reopens only after the latest independent review for every current-version evidence item is accepted.
- Existing API and database fail-closed archive guards remain unchanged.

### CI and delivery artifacts
- PR-head CI run #779: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/48742544519 — completed successfully on Linux test, Windows smoke/portable and PostgreSQL 16 integration.
- Main push CI run #780: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/48743086974 — completed successfully on the exact merge commit `33dcf49fff1415d00f49925ca7b06584e85b8ba1`; all three jobs (`test`, `windows-smoke`, `postgres-integration`) passed.
- Run #779 artifacts (retention until 2027-01-10):
  - `holding-smart-source-bundle`, ID `16499098497`, SHA-256 digest `5d69868905432c0f2e23a08f5fa033c2ef24f93028c309ed9dd0d2e743105b98`.
  - `holding-smart-source-manifest`, ID `16499068657`, SHA-256 digest `aea8c4de70e73dbe113dd2acc2d504c6852a319589bddfaaf4973bbfb9e3908c`.
  - `holding-smart-windows-portable`, ID `16499856574`, size 44,414,052 bytes, SHA-256 digest `947da0b0d3538f9415796790c1fbd5cd0f57215ee18e845fb5888b39f2022e49`.
- CI successfully ran Linux pytest, Docker builds and Compose PostgreSQL runtime smoke; PostgreSQL 16 integration tests; Windows SQLite tests, launcher/API smoke, self-contained portable build and portable EXE smoke outside the source checkout. All three PR-head jobs completed successfully.

### Release and progress boundary
- The software remains a development/pre-pilot release; no production deployment, confidential-data approval, security certification or organizational go-live is claimed.
- ACT-013 / GO-LIVE remains NO-GO until the outstanding operational, security, recovery, independent review, load/performance, browser E2E and UAT gates are evidenced and approved.
- Overall weighted project progress remains NOT RECALCULATED / NOT OWNER-APPROVED; do not infer a percentage from document or test counts.
- This checkpoint is based on GitHub commit/CI/API evidence. Run #779 artifacts are GitHub Actions artifacts, not Dropbox binaries; Dropbox binary upload/read-back has not been performed for these artifacts.


## Current implementation checkpoint — 2026-12-11 (after PR #67)

### Canonical source and verified concurrency regression
- Main merge commit: `74b16bec8f09521fe9ea53b52b8b33829af953f8` (PR #67).
- PR #67 adds `test_postgres_stock_movement_races_serialize_return_transfer_and_quality_transfer` to `tests/test_postgres_integration.py`; no runtime code, API route or database migration changed in that PR.
- The test covers supplier-return vs warehouse-transfer and accepted-to-rejected quality disposition vs warehouse-transfer, with exact post-race source/destination/rejected/return balance assertions.
- PR-head CI run #784 completed successfully on Linux `test`, PostgreSQL 16 `postgres-integration`, and Windows `windows-smoke`.
- Post-merge main runs #785 and #786 were still in progress at the time of this checkpoint; they are not counted as successful here.

### Candidate 038 — contract-obligation register pagination
- PR #68: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/68
- Implements bounded `offset` pagination for `GET /api/contract-obligations`, stable due-date/ID ordering, count and page metadata headers, and database-native PostgreSQL date parameters.
- The dashboard now consumes every page through the existing guarded `requestAllCommercial` helper and preserves status, text, overdue and reminder filters.
- Regression tests cover three-page concatenation, ordering, empty out-of-range pages, total/page headers, due-date and overdue filters, validation bounds, company separation, and PostgreSQL date binding.
- Local verification: **41 passed** across `tests/test_contracts.py`, `tests/test_dashboard.py`, and `tests/test_commercial.py`; Python compileall and both JavaScript syntax checks passed; the 121-file SHA-256 manifest was regenerated and verified.
- PostgreSQL was not available locally. PR CI run #791 had passed the PostgreSQL 16 job but Linux and Windows jobs were still running at the time of this checkpoint. PR #68 is open and must not be merged until all three jobs pass on its final head.

### Release and governance boundary
- Development/pre-pilot only. No production deployment, confidentiality approval, security certification or organizational go-live is claimed.
- ACT-013 / GO-LIVE remains NO-GO. Load/soak for 500+ users, independent security review and penetration test, SSO/MFA and recovery, TLS/reverse proxy and secrets, external WORM/checkpoint retention, off-site backup/key escrow/DR drills, browser E2E, UAT, monitoring/runbooks and deployment rehearsal remain release gates.
- Overall weighted project progress remains NOT RECALCULATED / NOT OWNER-APPROVED.

## Current implementation checkpoint — 2026-12-11 (after PR #68)

### Canonical source and merged implementation
- Canonical branch: `main`; current verified merge commit: `1d42ea4d0bf7ceb86cacb116dba665c80746797c`.
- PR #67 merged the PostgreSQL cross-operation inventory concurrency regression. PR-head CI #784 passed Linux, PostgreSQL 16 and Windows; post-merge main runs #785 and #786 also completed successfully.
- PR #68 (Candidate 038), `feat(contracts): paginate company obligation register`, was squash-merged as commit `1d42ea4d0bf7ceb86cacb116dba665c80746797c`.
- PR-head CI run #795 passed all three jobs: Linux `test`, PostgreSQL 16 `postgres-integration`, and Windows `windows-smoke`.
- Post-merge main CI run #796 was queued when this checkpoint was written. Its result is intentionally not claimed here; recheck the run before counting the merged head as CI-verified.

### Candidate 038 — contract-obligation register pagination
- `GET /api/contract-obligations` now supports bounded `limit/offset`, deterministic `due_date,id` ordering and total/page metadata headers.
- PostgreSQL date predicates use native `date` values; SQLite retains ISO date strings.
- The dashboard reads every result page through the guarded shared pagination helper while preserving status, text, overdue and reminder filters.
- Regression tests cover multi-page concatenation, ordering, empty pages, metadata headers, date/overdue filters, validation limits, company isolation and PostgreSQL parameter types.
- Local focused verification: 41 passed across contracts, dashboard and commercial test groups; Python compilation and JavaScript syntax checks passed; the 121-file SHA-256 manifest verified. Local PostgreSQL was unavailable, so PostgreSQL-specific validation is based on the passing PostgreSQL 16 CI job.

### Release and governance boundary
- Development/pre-pilot only. No production deployment, security certification, confidential-data approval or organizational go-live is claimed.
- ACT-013 / GO-LIVE remains NO-GO. Deadlock/serialization-retry tests, 500+ user load/soak testing, SSO/MFA and recovery, production TLS/secrets, independent review and penetration test, immutable off-site audit retention, backup/restore/DR exercises, browser E2E, UAT, monitoring/runbooks and deployment rehearsal remain release gates.
- Overall weighted project progress remains NOT RECALCULATED / NOT OWNER-APPROVED.

## Current implementation checkpoint — 2026-12-11 (after PR #69)

### Canonical source and verified implementation
- Canonical branch: `main`; latest code merge commit: `1e63d07d2ac3ff783ea49a553389bc4343479af1` (PR #69).
- PR #67 / Candidate 037: cross-operation inventory return/transfer and quality/transfer race test merged; PR CI #784 and main runs #785/#786 passed.
- PR #68 / Candidate 038: contract-obligation pagination merged as `1d42ea4d0bf7ceb86cacb116dba665c80746797c`; PR CI #795 and post-merge main CI #796 passed. Documentation-only main runs #797/#798 also passed.
- PR #69 / Candidate 039: transient PostgreSQL transaction errors merged as `1e63d07d2ac3ff783ea49a553389bc4343479af1`.
- PR-head CI run #800 passed all three jobs: Linux `test`, PostgreSQL 16 `postgres-integration`, and Windows `windows-smoke`. PostgreSQL logs show the expected test-generated deadlock victim; the integration job passed. Windows launcher, standalone EXE smoke test and portable archive creation passed.
- Post-merge main CI run #801 completed successfully on exact merge commit `1e63d07d2ac3ff783ea49a553389bc4343479af1`: Linux `test`, PostgreSQL 16 `postgres-integration`, and Windows `windows-smoke` all passed.

### Candidate 039 — PostgreSQL deadlock / serialization error boundary
- `app/database.py` maps PostgreSQL SQLSTATE `40P01` (deadlock detected) and `40001` (serialization failure) to a typed `TransientTransactionError` on query, executemany and commit boundaries. Failed commits are rolled back before the connection is closed; unique violations retain their existing integrity-error mapping.
- `app/main.py` returns a controlled HTTP 503 with a stable error code and `Retry-After: 1`; it explicitly marks the condition as transient and `automatic_retry=false`, without exposing database SQLSTATE.
- No automatic whole-request retry is implemented: endpoint business actions are not all proven idempotent and can include external side effects. Callers must inspect operation status and avoid duplicate submissions.
- Unit coverage exercises 40001/40P01 in execute, executemany and commit, rollback/close lifecycle, unique violation compatibility, unrelated SQLSTATE passthrough and response fields.
- PostgreSQL integration test deliberately forms an advisory-lock cycle; the expected one deadlock abort / one commit was observed on PostgreSQL 16 CI.
- CI #800 artifacts were retrieved and re-packaged for handover. Source manifest verified **121/121** files; Windows Portable SHA manifest verified **1,510/1,510** files. Standalone release bundle SHA-256: `709b8277b978effbc8c0b103e6c379309fb98e54b6f098498a32228238711953`; Windows Portable ZIP SHA-256: `73ab5bceb1b8d11ddd0ed4472b30fc253d69893340d1bb3e835fbe6fda63c99a`.
- Local candidate-focused validation: `tests/test_database.py` **12 passed**; `compileall`, `node --check app/static/app.js`, and `node --check app/static/contract_assignments.js` passed. Full Linux suite on PR #800 reported **165 passed, 19 skipped, 1 warning**.

### Release and governance boundary
- Development/pre-pilot only. No production deployment, security certification, confidential-data approval or organizational go-live is claimed.
- ACT-013 / GO-LIVE remains NO-GO. Remaining release gates: idempotency keys/outbox and safe application-level retry policy if required; representative 500+ user load/soak; SSO/MFA and recovery; production TLS/reverse proxy/secrets; independent security review and penetration test; immutable off-site audit retention; backup/restore/DR; browser E2E; UAT; monitoring/runbooks; and deployment rehearsal.
- Windows Portable remains a single-machine SQLite/loopback package; its successful CI smoke test does not make it a multi-user production deployment.
- Overall weighted project progress remains NOT RECALCULATED / NOT OWNER-APPROVED.

## Current implementation checkpoint — 2026-12-11 (after PR #70 / Candidate 040)

### Canonical source and verified implementation
- Canonical branch: `main`; latest code merge commit: `90b027159367129a651b337fbc2f8adb660bb128` (PR #70).
- PR #70 / Candidate 040 was merged after final PR-head CI #809 passed Linux `test`, PostgreSQL 16 `postgres-integration`, and Windows `windows-smoke`.
- Post-merge CI #810 ran on exact merge commit `90b027159367129a651b337fbc2f8adb660bb128`; all three jobs completed successfully.
- Previous Candidates 037–039 remain merged: cross-operation inventory concurrency regression, contract-obligation pagination, and PostgreSQL deadlock/serialization error handling.

### Candidate 040 — transaction-scoped idempotency for stock transfer
- Optional `Idempotency-Key` is supported on `POST /api/commercial/stock-transfers` only. Existing callers without the header retain the previous behaviour.
- The key is scoped by company, authenticated actor, and operation. The validated request is normalized and SHA-256 hashed.
- The idempotency record, posted stock movement, audit event, and serialized 201 response commit in the same DB transaction. A concurrent duplicate waits on the unique key and receives the committed original response with `Idempotency-Replayed: true`.
- Reuse of the same key with a different payload returns HTTP 409. Malformed keys are rejected with HTTP 422. The retention window is seven days; expired rows are cleaned within the current company context.
- SQLite development storage and PostgreSQL migration `033_api_idempotency_records.sql` are included. PostgreSQL RLS restricts records by both the signed company context and the authenticated user context.
- Regression tests cover invalid keys, successful replay, response equality, no duplicate stock transfer, mismatched body conflict, and concurrent PostgreSQL requests. The PostgreSQL migration/backup restore tests were updated to include migration 033.
- Scope boundary: no blanket idempotency was added to purchase orders, receipts, supplier returns, contract requests, or other write endpoints. These require individually designed operation semantics and tests.

### Candidate 040 — verified delivery package
- GitHub PR #809 artifacts were retrieved and packaged. Source manifest verified **122/122** files; Windows Portable SHA manifest verified **1,510/1,510** files.
- Release bundle SHA-256: `13c4a6308a0c5aeb010976e4f03173696b0a8e609b8dd442632c40cdd6e96e3f`.
- Source ZIP SHA-256: `01673ee00866d2d7c5f3947b7067667498ece1d6a4db755a99066ef976fb8f1c`.
- Windows Portable ZIP SHA-256: `f241eb16f5a824a425a49ece2b6bf78d3ced11ec6e323d18452772bb54e36f54`.
- The Windows Portable is a single-machine SQLite/loopback package, not the PostgreSQL multi-user deployment for 20+ companies / 500+ users.

### Release and governance boundary
- Development/pre-pilot only. No production deployment, security certification, confidential-data approval, or organizational go-live is claimed.
- ACT-013 / GO-LIVE remains NO-GO. Remaining gates include idempotency for other critical write routes (with route-specific semantics), an outbox where external side effects require it, load/soak for 500+ users, SSO/MFA and recovery, production TLS/reverse proxy/secrets, independent review and penetration test, immutable off-site audit retention, backup/restore/DR, browser E2E, UAT, monitoring/runbooks, and deployment rehearsal.
- Overall weighted project progress remains NOT RECALCULATED / NOT OWNER-APPROVED.

## Current implementation checkpoint — 2026-12-11 (after PR #71 / Candidate 041)

### Canonical source and verified implementation
- Canonical branch: `main`; latest code merge commit: `3c0ce30c076a9bc7f9aa97b9b3c2846c9dcab071` (PR #71).
- PR #70 / Candidate 040 is merged: idempotency for stock transfer creation. PR CI #809 and post-merge main CI #810 passed Linux, PostgreSQL 16 and Windows.
- PR #71 / Candidate 041 is merged: idempotency for supplier return creation. Final PR-head CI #814 passed Linux, PostgreSQL 16 and Windows. Post-merge main CI #815 was queued when this checkpoint was written; recheck it before marking the exact merge commit post-merge verified.
- Earlier Candidates 037–039 remain merged: cross-operation inventory concurrency regression, contract-obligation pagination, and PostgreSQL deadlock/serialization error handling.

### Candidate 041 — transaction-scoped idempotency for supplier returns
- Optional `Idempotency-Key` is supported on `POST /api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/returns`.
- Key scope includes company, authenticated actor, operation, order ID and receipt ID. Including the route resource IDs prevents replay of a prior return response for a different order or receipt.
- The canonical validated payload is SHA-256 hashed. The reservation and stored response share the same transaction as the return header, return-item allocations, inventory effect and audit event.
- A repeat with identical key and body replays the original HTTP 201 response with `Idempotency-Replayed: true`; reuse with different body returns HTTP 409. No header preserves the previous behavior.
- SQLite end-to-end coverage checks replay equality, one return row and 409 for a changed body. PostgreSQL 16 integration coverage races two same-key returns and checks exactly one return row plus a replayed response. Existing inventory return/transfer race coverage remains active.
- Scope boundary: idempotency is implemented only for stock transfers (Candidate 040) and supplier returns (Candidate 041). Receipt creation, purchase-order creation/issue, contract requests, amendments, assignments, and other writes are not blanket-enabled.

### Release and governance boundary
- Development/pre-pilot only. No production deployment, security certification, confidential-data approval, or organizational go-live is claimed.
- ACT-013 / GO-LIVE remains NO-GO. Remaining gates include idempotency for other critical writes using route-specific semantics, a transactional outbox where external side effects require it, load/soak for 500+ users, SSO/MFA and recovery, production TLS/reverse proxy/secrets, independent review and penetration test, immutable off-site audit retention, backup/restore/DR, browser E2E, UAT, monitoring/runbooks, and deployment rehearsal.
- Windows Portable remains a single-machine SQLite/loopback package, not the PostgreSQL multi-user deployment for 20+ companies / 500+ users.
- Overall weighted project progress remains NOT RECALCULATED / NOT OWNER-APPROVED.

## Current implementation checkpoint — 2026-12-11 (after PR #73 / Candidate 043)

### Canonical source and verified CI
- Latest code merge on `main`: Candidate 043 commit `d1542d73ab0681986323c82a688b34642e3094c1` (PR #73).
- PR-head CI #824 passed Linux, PostgreSQL 16 and Windows. PostgreSQL integration verifies two concurrent same-key purchase-order awards result in one order and one replayed response; Windows Portable build and smoke-test passed.
- Post-merge main CI #827 was in progress when this checkpoint was prepared. Verify all three jobs before marking the exact merge commit post-merge CI-verified.
- Candidate 042 post-merge main CI #821 passed all three jobs. Documentation CI runs #822/#823 completed successfully.

### Implemented transaction-scoped idempotency
- Candidate 040: `POST /api/commercial/stock-transfers`.
- Candidate 041: supplier returns via `POST /api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/returns`; key scope includes tenant, authenticated user, operation, order ID and receipt ID.
- Candidate 042: purchase receipt creation via `POST /api/commercial/purchase-orders/{order_id}/receipts`; key scope includes tenant, authenticated user, operation and order ID.
- Candidate 043: purchase-order award/creation via `POST /api/commercial/purchase-orders`; key scope includes tenant, authenticated user and operation, with canonical payload hash including quotation ID and PO number.
- On each enabled endpoint, the key reservation and serialized response commit in one transaction with the business record, inventory/financial effects and audit event. Same key + same request replays the original HTTP 201 response with `Idempotency-Replayed: true`; same key + changed request returns HTTP 409. The header remains optional.
- SQLite and PostgreSQL coverage includes response equality, prevention of duplicate records, changed-payload conflicts and concurrent same-key requests. PostgreSQL uses migration 033 and tenant/user-scoped RLS.

### Release and governance boundary
- Idempotency is not blanket-enabled: RFQ creation/quotation submission, contract requests, amendments, assignments, and other remaining writes need route-specific implementation and tests.
- Development/pre-pilot only. ACT-013 / GO-LIVE remains NO-GO. Remaining gates include idempotency for other critical write routes, transactional outbox where external side effects require it, load/soak for 500+ users, SSO/MFA and recovery, production TLS/reverse proxy/secrets, independent review and penetration test, immutable off-site audit retention, backup/restore/DR, browser E2E, UAT, monitoring/runbooks and deployment rehearsal.
- Windows Portable remains a single-machine SQLite/loopback package, not the PostgreSQL multi-user deployment for 20+ companies / 500+ users.
- Overall weighted project progress remains NOT RECALCULATED / NOT OWNER-APPROVED.

### Candidate 064 — idempotency ثبت درخواست قرارداد — 2026-12-12

- مسیر `POST /api/contract-requests` اکنون از `Idempotency-Key` اختیاری پشتیبانی می‌کند؛ عملیات در محدوده شرکت، کاربر و نوع عملیات scope شده است.
- ثبت درخواست، شماره پیگیری CR، audit event و serialized response در یک تراکنش ذخیره می‌شوند. همان کلید/محتوا پاسخ قبلی و `Idempotency-Replayed: true` می‌دهد؛ payload متفاوت با همان کلید HTTP 409 می‌گیرد.
- SQLite از `BEGIN IMMEDIATE` استفاده می‌کند و آزمون race هم‌زمان به suite اضافه شده است؛ آزمون concurrency متناظر PostgreSQL 16 در `tests/test_postgres_integration.py` اضافه شده است.
- داشبورد کلید و fingerprint را per-tab در sessionStorage حفظ می‌کند تا ارسال مجدد پس از timeout/refresh تکراری ثبت نشود.
- دامنه عمداً محدود است: start-review، decision و تبدیل درخواست به قرارداد هنوز idempotency مستقل ندارند.
- این Candidate تا موفقیت CI جدید روی commit آن تأییدشده محسوب نمی‌شود؛ PR #90 همچنان باید بازبینی مستقل شود و GO-LIVE برابر NO-GO است.

### Candidate 067 — idempotency تبدیل درخواست تأییدشده به پیش‌نویس — 2026-12-13

- مسیر `POST /api/contract-requests/{request_id}/create-contract` از کلید اختیاری `Idempotency-Key` استفاده می‌کند. fingerprint شامل شرکت، شناسه درخواست، الگو، شماره و عنوان قرارداد است.
- ارسال مجدد با کلید/داده یکسان پاسخ HTTP 201 اولیه را replay می‌کند؛ کلید یکسان با محتوای متفاوت HTTP 409 می‌دهد.
- ساخت قرارداد، نسخه اول و snapshot الگو، پیوند درخواست، دو رویداد ممیزی و پاسخ replay در یک تراکنش commit می‌شوند.
- UI کلید pending را به تفکیک payload و tab ذخیره می‌کند؛ submit button در حال پردازش غیرفعال می‌شود و پس از موفقیت کلید پاک می‌شود.
- آزمون SQLite برای replay و mismatch و آزمون PostgreSQL 16 برای دو تبدیل هم‌زمان با یک کلید اضافه شده‌اند. این Candidate تا تکمیل CI جدید بر commit نهایی تأییدشده نیست.
- PR #90 همچنان نباید بدون بازبینی مستقل merge شود؛ GO-LIVE برابر NO-GO است.

### Candidate 069 — جلوگیری از ثبت چندباره مراحل گردش درخواست — 2026-12-13

- مسیر start-review با دامنه `contracts.request.start_review` و fingerprint شرکت/درخواست از idempotency پشتیبانی می‌کند.
- مسیر decision با دامنه `contracts.request.decision` و fingerprint شرکت/درخواست/تصمیم/توضیح از idempotency پشتیبانی می‌کند.
- Claim کلید بعد از authorize و کنترل وجود درخواست و پیش از کنترل وضعیت transition انجام می‌شود تا retry پس از commit همان پاسخ اولیه را replay کند.
- تغییر وضعیت، audit event و پاسخ نهایی در یک تراکنش ذخیره می‌شوند. UI برای هر عملیات کلید pending جداگانه نگه می‌دارد.
- آزمون‌های SQLite برای replay و mismatch و آزمون PostgreSQL برای دو درخواست هم‌زمان در هر دو مسیر افزوده شده‌اند. وضعیت اعتبار این Candidate منوط به CI تازه است.

### Candidate 071 — idempotency گردش اصلی تأیید قرارداد — 2026-12-13

- `POST /api/contracts/{contract_id}/submit` اکنون از کلید `Idempotency-Key` استفاده می‌کند. fingerprint شرکت، قرارداد و نسخه جاری را شامل می‌شود.
- `POST /api/contracts/{contract_id}/approvals` نیز از همین سازوکار استفاده می‌کند؛ fingerprint شامل شرکت، قرارداد، نسخه جاری، مرحله، هویت تأییدکننده مؤثر، تصمیم و توضیح است. در احراز هویت فعال، هویت از نشست گرفته می‌شود و مقدار ارسالی کلاینت ملاک نیست.
- Claim کلید پس از احراز نقش و بررسی وجود قرارداد و قبل از کنترل وضعیت گردش انجام می‌شود. قفل ردیف قرارداد، ثبت/تغییر وضعیت، سابقه append-only، audit event و پاسخ replay در یک تراکنش commit می‌شوند.
- same-key/same-payload پاسخ قبلی HTTP 200 را replay می‌کند؛ تغییر fingerprint خطای HTTP 409 می‌دهد.
- رابط کاربری کلیدهای pending را جداگانه برای ارسال و هر مرحله تأیید نگه می‌دارد و فقط پس از موفقیت پاک می‌کند. آزمون SQLite برای replay/mismatch و آزمون PostgreSQL برای رقابت هم‌زمان ارسال/تأیید و تکمیل سه مرحله اضافه شده است.
- ترتیب حقوقی، مالی و مدیر ارشد، استقلال تأییدکنندگان، الزام نسخه جدید پس از رد و شرط عدم بایگانی قبل از تأیید و پذیرش شواهد امضا تغییری نکرده‌اند. وضعیت اعتبار این Candidate منوط به CI تازه است.

### Candidate 073 — Idempotency بازبینی مدرک امضا و بایگانی — 2026-12-13

- مسیر `POST /api/contracts/{contract_id}/signatures/{evidence_id}/review` کلید `Idempotency-Key` می‌پذیرد؛ fingerprint شرکت، قرارداد، مدرک و نسخه immutable آن، هویت بازبین، تصمیم و توضیح را پوشش می‌دهد.
- Claim پس از احراز مجوز و یافتن منبع، اما پیش از کنترل وضعیت جاری انجام می‌شود؛ retry همان بررسی پس از ایجاد نسخه بعدی یا بایگانی نیز پاسخ اولیه را replay می‌کند. درخواست تازه همچنان باید نسخه جاریِ تأییدشده و استقلال بازبین را رعایت کند.
- مسیر بایگانی `POST /api/contracts/{contract_id}/transition?target=archived` نیز idempotent شده است. fingerprint شرکت، قرارداد، نسخه جاری و نسخه تأییدشده را ثبت می‌کند؛ claim قبل از اجرای گیت بایگانی قرار دارد تا retry پس از commit همان پاسخ را بازگرداند.
- درج بررسی، audit و پاسخ idempotency در همان تراکنش باقی می‌مانند؛ تغییرات در archive gate، ترتیب تأیید قرارداد، immutability شواهد و شرط پذیرش آخرین بررسی مستقل ایجاد نشده است.
- تست SQLite برای replay، mismatch، replay پس از بایگانی و عدم ثبت audit/review تکراری افزوده شده است. تست PostgreSQL برای رقابت هم‌زمان بازبینی و بایگانی افزوده شده و تا اجرای CI معتبر نیست.

### Candidate 074 — نگه‌داشتن cleanup فایل رمزگذاری‌شده تا پایان COMMIT — 2026-12-13

- در مسیر upload سند قرارداد و تولید DOCX/PDF، فراخوانی `db.commit()` اکنون داخل همان بلوک `try/except` پاک‌سازی فایل قرار دارد. شکست قابل مشاهده‌ی COMMIT پس از نوشتن فایل رمزگذاری‌شده باعث حذف object تازه‌نوشته‌شده و rollback/بستن اتصال می‌شود.
- پیش از این اصلاح، خطای COMMIT در `__exit__` context manager رخ می‌داد و از `except` داخلی می‌گذشت؛ در نتیجه امکان orphan شدن فایل رمزگذاری‌شده وجود داشت.
- آزمون `test_document_upload_commit_failure_removes_encrypted_orphan` شکست COMMIT را شبیه‌سازی و عدم باقی‌ماندن metadata و فایل `.enc` را بررسی می‌کند. آزمون‌های documents/signatures/contracts در اجرای محلی: 25 passed.
- این اصلاح atomicity توزیع‌شده فایل‌سیستم و DB را ادعا نمی‌کند؛ قطع برق/فرایند یا نتیجه COMMIT مبهم همچنان نیازمند reconciliation/outbox و job پاک‌سازی مستقل است.
- Candidate 074 تا اجرای CI تازه روی commit نهایی تأییدشده نیست.


### Candidate 100 / 101 — ثبت تکرارپذیر مدارک امضای قرارداد و گیت PostgreSQL — 2026-12-15

- Candidate 100 از commit دقیق 1964354b0cfbc00c7713db53108f9cef318ed4af پیاده‌سازی شده است؛ مسیر POST /api/contracts/{contract_id}/signatures با Idempotency-Key و expected_current_version نسخه‌محور شده است.
- درخواست کلیددار بدون نسخه مورد انتظار با HTTP 422 رد می‌شود؛ نسخه stale با HTTP 409 رد می‌شود و رزرو موقت کلید باید rollback شود.
- ثبت مدرک، رویداد ممیزی و پاسخ HTTP 201 در یک تراکنش تکمیل می‌شوند؛ retry دقیق همان پاسخ را با Idempotency-Replayed: true بازیابی می‌کند. payload متفاوت با همان کلید 409 است.
- Candidate 101 آزمون PostgreSQL امضا را به job صریح PostgreSQL 16 در CI متصل می‌کند و سناریوهای نبود نسخه، نسخه stale و rollback، ثبت هم‌زمان، mismatch، replay پس از archive، رد عملیات جدید پس از archive و شمارش رکوردهای signature/idempotency/audit را پوشش می‌دهد.
- هیچ migration جدیدی اضافه نشده است؛ migration 033 و جدول idempotency موجود استفاده می‌شوند.
- تغییرات روی شاخه مستقل feat/candidate-101-signature-evidence-postgres-ci-2026-12-15 و مبتنی بر commit 1964354b0cfbc00c7713db53108f9cef318ed4af نگهداری می‌شوند؛ main تغییر نکرده است.
- وضعیت آزمون و انتشار فقط پس از اجرای CI روی همین commit و بررسی خروجی jobها قابل ارتقا است. Go-Live تا تکمیل گیت‌های امنیت، UAT، بازیابی و بار همچنان NO-GO است.


### Candidate 117 — Windows automatic localhost port selection (2026-12-21)

- Stacked on Candidate 116 head `369000abc48ba7b8a486cb1c1ef3216e6a124523`; branch `feature/candidate-117-windows-auto-port-2026-12-21`.
- Windows source and portable launchers now request an OS-assigned port (port 0), report the actual Dashboard/API docs URLs, and retain loopback-only access. The same already-bound socket is passed to Uvicorn.
- The Windows CI smoke tests intentionally occupy port 8000 and verify the app on a different selected port, including health, Dashboard and OpenAPI checks.
- Four focused launcher tests cover dynamic URL output, default port 0, loopback restriction and port range.
- No migration/schema or business workflow changes.
- Initial Candidate 117 CI found a PowerShell harness issue when the stdout capture was still empty; null-safe handling was added. Current Candidate 117 full CI is pending and must pass before merge.
- Candidate 116 remains the parent line; PR #129 is still Draft/unmerged and Candidate 117 must remain stacked until that parent is accepted.
- Product remains development/pre-pilot; production GO-LIVE is NO-GO. Refer to `docs/CANDIDATE_117_AUTOMATIC_LOCAL_PORT.md` for the complete change report and source/governance boundaries.


### Candidate 117 — CI acceptance closed (2026-12-22)

- Candidate 117 head `04074b0243798c969cd1f0be2629dbb9a60987a3` passed all four required GitHub Actions jobs: test, postgres-integration, browser-e2e and windows-smoke (run #1257). Run #1256 on the immediately preceding socket normalization commit also passed all four jobs.
- Windows Uvicorn binding was corrected to normalize both the Windows single-socket return and POSIX list return. CI deliberately held 127.0.0.1:8000 and verified a different OS-selected port.
- Candidate 117 PR #132 remains Draft and stacked on Candidate 116 PR #129; no merge or production approval has occurred.

### Candidate 118 — Version-aware draft contract metadata editing (2026-12-22)

- Branch `feature/candidate-118-draft-contract-metadata-2026-12-22` is stacked on the accepted-CI Candidate 117 head `04074b0243798c969cd1f0be2629dbb9a60987a3`; PR #133 is the draft continuation.
- Closes the recorded CON-014 gap with `PATCH /api/contracts/{contract_id}/metadata`, requiring company scope and `expected_current_version`.
- Only active drafts can be edited; minimum role is existing `specialist`. Stale versions, duplicates, cross-company access and in-review/approved/archived records are rejected.
- Successful correction creates a new contract version, carries forward the prior body snapshot, updates root metadata, and writes one idempotent response and append-only audit event in the same transaction.
- Contract register exposes an edit action only for active drafts and uses the same form with explicit edit/cancel state, expected-version guard and idempotency key.
- Added SQLite/API, RBAC/company-scope, UI, PostgreSQL concurrent idempotency and Chromium browser regression tests. CI on Candidate 118's exact head remains pending.
- No migration was intentionally added; existing tables and integrity controls are reused. Full write-endpoint idempotency inventory and DOC-001 required-field policy remain open.
- Production GO-LIVE remains NO-GO pending independent security, identity, audit-retention, backup/DR, load/soak and business UAT gates.


### Candidate 121 — WCAG 2.2 contrast-token hardening (2026-12-22)

- Branch `feature/candidate-121-wcag-contrast-fix-2026-12-22`; PR #136 is a Draft continuation stacked on Candidate 120, not merged into `main`.
- Shared tokens were adjusted for secondary text, control borders and focus outlines. Automated luminance/contrast assertions cover text >=4.5:1 and non-text/focus >=3:1 for the targeted components.
- Exact-head CI #1293 on `45d423eb2e3b3de2868ceaf2ea9be335f3b53191` reported Linux/SQLite 21/21, PostgreSQL 16 15/15, Chromium 10/10 and Windows smoke 15/15. This is targeted automated evidence, not a full manual WCAG 2.2 AA audit or certification.

### Candidate 122 — DOC-001 template placeholder preflight (2026-12-22)

- Branch `feature/candidate-122-template-placeholder-preflight-2026-12-22`; PR #137 is Draft/open and stacked on Candidate 121. Exact head `8b1373451442a88a6ea5116286f2a917fe454e76`.
- Added company-scoped, specialist-authorized preflight for known-empty, unknown and malformed placeholders. It returns field identifiers only, does not disclose contract/template content, and does not infer legal requiredness. Empty known fields remain advisory until a versioned Legal/Business policy is approved.
- DOCX/PDF generation uses the contract version returned by preflight; stale version returns 409. No database migration was introduced.
- Exact-head CI #1308 / run ID `50910453572` completed successfully: Linux/SQLite 21/21, PostgreSQL 16 15/15, Chromium E2E 10/10, Windows smoke 15/15. The source manifest verified 187 records with no missing/mismatched path; outer/nested ZIP integrity checks passed.
- Artifact IDs: Source `17485603094`; Manifest `17485458570`; Windows Portable `17484578622`. The portable package remains a single-user SQLite/loopback test/demo build, not a production deployment.

### Candidate 123 — Chromium verification of template-preflight acknowledgement and version pin (2026-12-22)

- Branch `feature/candidate-123-template-preflight-browser-e2e-2026-12-22`, created from Candidate 122 exact head `8b1373451442a88a6ea5116286f2a917fe454e76`; test update commit `307f83e557ad07bd1de4d4ae21df001eb1f8c3fb`.
- Extends the existing browser lifecycle fixture to include two intentionally empty known placeholders (`start_date`, `notes`), acknowledges the Persian browser warning, verifies that the DOCX request carries `expected_current_version=2`, and confirms the generated Word draft in the UI.
- Test-only change; no product code, schema, migration, authorization, workflow or legal policy changed. CI #1312 confirmed the preflight assertions, then exposed an ambiguous legacy selector once both the generated Word draft and signed PNG were in the list. The selector was narrowed to the exact signed-PNG filename. Exact-head CI #1315 / run ID `51151108558` on `fa7f27e9b2af379b1b56c97f9e70fec8c3b1e766` completed successfully in all four jobs: Linux/SQLite, PostgreSQL 16, Chromium E2E and Windows smoke.
- Production remains NO-GO pending independent security, SSO/MFA, externally protected immutable audit, backup/DR, monitoring, load/soak for 20+ companies / 500+ users, owner decisions and UAT.


### Candidate 123 — exact-head acceptance refresh (2026-12-22)

- PR #138 remains Draft/open and stacked on Candidate 122. Final branch head: `6343ef05994e8d8312dcfd8ee2b8d9d2cd635b71`.
- Exact-head CI #1316 / run ID `51152095133` succeeded in all four jobs: Linux/SQLite, PostgreSQL 16, Chromium browser E2E and Windows smoke.
- Artifacts from run #1316: Windows Portable `17587645764`; Source Bundle `17586474978`; Source Manifest `17586108544`. Parent release boundary remains a single-user SQLite/loopback test package.

### Candidate 124 — PDF preflight and cancel-path browser verification (2026-12-22)

- Branch `feature/candidate-124-pdf-preflight-browser-e2e-2026-12-22`, created from Candidate 123 exact head `6343ef05994e8d8312dcfd8ee2b8d9d2cd635b71`.
- Extends the existing authenticated Chromium contract lifecycle test. It checks PDF preflight with empty known placeholders, verifies that dismissing the Persian warning sends no PDF generation request, then accepts the warning and requires HTTP 201 with `expected_current_version=2` plus the PDF success message.
- Test-only change: no product API/schema/workflow/authorization or requiredness policy changed. Initial browser run showed the test asserted before the async preflight GET response returned; this was a synchronization flaw in the new test. The browser test now waits for the actual preflight response, checks `empty_fields`, and then verifies cancel/no-POST and accept/version-pinned PDF paths. Exact-head CI #1324 / run ID `51154912430` on `6a109799c7b1b5a2819c6179a57f16d21835322c` passed all four jobs.
- Production remains NO-GO pending independent security, identity/SSO/MFA, immutable external audit, backup/DR, load/soak for 20+ companies / 500+ users, monitoring, owner approvals and UAT.


### Candidate 124 — exact-head test acceptance refresh (2026-12-22)

- PR #139 remains Draft/open and stacked on Candidate 123. Final commit at this checkpoint: `6a109799c7b1b5a2819c6179a57f16d21835322c`.
- CI #1324 / run ID `51154912430` on final head `6a109799c7b1b5a2819c6179a57f16d21835322c` completed successfully in all four jobs: Linux/SQLite, PostgreSQL 16, Chromium browser E2E and Windows smoke.
- Artifact IDs: Windows Portable `17589200291`; Source Bundle `17588073812`; Source Manifest `17587729573`.
- Local consolidated delivery archive: `HoldingSmart_Candidate124_Local_Test_Delivery_2026-12-22.zip` (45,146,794 bytes), SHA-256 `5fecf24c19b8cc368c75f65061384d917315bc549d35bcd6a5f98c1b12ad4c2a`. ZIP CRCs passed; source manifest 189/189 and portable SHA inventory 1,512/1,512 verified.

### Candidate 125 — contract-to-procurement traceability browser coverage (2026-12-22)

- Branch `feature/candidate-125-commercial-contract-rfq-trace-browser-e2e-2026-12-22`, created from Candidate 124 final branch commit `6a109799c7b1b5a2819c6179a57f16d21835322c`.
- Extends the authenticated commercial Chromium E2E to create a company contract through the contracts UI, link it through the RFQ form, verify the RFQ saves the same contract identifier, award a quotation/create a purchase order, then verify the contract-side read-only trace panel shows the exact RFQ, PO and supplier.
- Test-only change; the existing API/DB same-company checks and procurement inheritance are not rewritten. No API/schema/migration/business behavior changed.
- Test commit: `5145e770bbc8a8bc54acf3bbde7733f2d521fd4b`. Exact-head CI #1331 / run ID `51156505442` on final head `6931ba0c5bd2f7e6e75cf967b2a13d8dc3aa2c9b` passed all four jobs (Linux/SQLite, PostgreSQL 16, Chromium, Windows smoke). Report: `docs/CANDIDATE_125_COMMERCIAL_CONTRACT_TRACE_BROWSER_E2E.md`.
- Production remains NO-GO pending independent security, SSO/MFA, external immutable audit, backup/DR, monitoring, 20+ company / 500+ user load/soak, owner decisions and UAT.


### Candidate 125 — exact-head acceptance and artifact verification (2026-12-22)

- PR #140 / branch `feature/candidate-125-commercial-contract-rfq-trace-browser-e2e-2026-12-22`, Draft/Open and not merged. Exact code/test commit tested: `6931ba0c5bd2f7e6e75cf967b2a13d8dc3aa2c9b`.
- GitHub Actions #1331 / run ID `51156505442` succeeded in all four jobs: Linux/SQLite, PostgreSQL 16, Chromium authenticated browser E2E, Windows smoke.
- Artifact IDs: Windows Portable `17589616981`; Source Bundle `17588611799`; Source Manifest `17589760373`.
- Integrity: Source archive 203 entries/CRC PASS; source Manifest 190/190 matched, no missing/mismatches; Portable archive 1,518 entries/CRC PASS; 1,512/1,512 portable checksums matched.
- Local test delivery: `HoldingSmart_Candidate125_Local_Test_Delivery_2026-12-22.zip`, 45,150,767 bytes, SHA-256 `dc699be22b984b1acf99c6e8bcd340dad217ab6d01f8a8fe58d94dd44c98b9aa`.
- Delivery is Windows single-user SQLite/loopback test only. PR remains Draft/Open; GO-LIVE remains NO-GO.

### Candidate 126 — selected-contract entry to the existing obligation-assignment module (2026-12-22)

- Root-cause correction: the first UI attempt duplicated the dynamically-created shared assignment panel's DOM ID. Chromium CI showed the shared module then had no form and raised null-element `addEventListener` errors. The duplicate static panel/duplicate app.js assignment form were removed.
- `app/static/app.js` now adds an assignment action and assignment state to open/in-progress obligations in the selected contract panel; the action delegates to `window.openContractObligationAssignment` in the existing `app/static/contract_assignments.js` module. This module remains the sole assignment form/persistence path and refreshes the selected-contract obligations after each write.
- Existing safeguards remain: active same-company member selector, specialist role, append-only audit, persistent Idempotency-Key and server-side authorization. No schema/migration/backend auth changes.
- Authenticated Chromium E2E covers creation, direct selected-contract assignment, manager personal inbox, and specialist unassignment; current test commits `20e21f03e15fead44ffa6b7e6facd76c27f86936` and context ordering fix `9f8d28763865ead0f873dc1c13c7c63f78ca3c4c`.
- Latest exact-head CI #1355 / run ID `51160825012` on `9f8d28763865ead0f873dc1c13c7c63f78ca3c4c` was queued at checkpoint time. No acceptance claim until Linux/SQLite, PostgreSQL 16, Chromium and Windows all pass on the exact final commit.
- PR #141 remains Draft/Open/unmerged. Report: `docs/CANDIDATE_126_CONTRACT_OBLIGATION_ASSIGNMENT_UI.md`.

### Candidate 126 — exact-head PASS and Dropbox binary delivery reconciliation (2026-12-22)

- Exact final tested product head `9af4550d0c02326a352a857e6db0bd0a35c6e28a`; CI #1357 / run ID `51160982679` completed with success in Linux/SQLite, PostgreSQL 16, Chromium and Windows smoke. PR #141 remains Draft/Open/unmerged.
- Artifacts from exact run #1357: Portable ID `17591150888`, Source Bundle ID `17590273385`, Manifest ID `17590604508`. Source ZIP 204 entries/CRC PASS; 191/191 manifest checks; Portable ZIP 1,518 entries/CRC PASS; embedded 1,512/1,512 checksums.
- Local consolidated delivery path: `HoldingSmart_Candidate126_Local_Test_Delivery_2026-12-22.zip`; size 45,158,591 bytes; SHA-256 `132b705f1c8ae6eeb1148860164b757802101e29473c55749bc29c305b4985af`; outer ZIP CRC PASS.
- Confirmed Dropbox uploads under `05_Final_Handover`: Portable CI1357 (44,512,880 bytes), Source Bundle CI1357 (648,156 bytes), Source Manifest CI1357 (9,801 bytes), and canonical consolidated `HoldingSmart_Candidate126_Local_Test_Delivery_2026-12-22_Revalidated.zip` (45,158,591 bytes, ID `id:dGNhxE6zp50AAAAAAAAGZg`).
- A first upload under the unsuffixed consolidated name reports 45,150,767 bytes in Dropbox metadata, which differs from the verified local package size. The `Revalidated` Dropbox copy has the exact local byte size; use that path as the canonical Dropbox package. Keep the first upload as a superseded snapshot unless the user requests cleanup.
- No production deployment. Portable remains Windows/SQLite/loopback single-user test; GO-LIVE=NO-GO. Whole-project weighted progress remains not calculable/owner-approved without WBS/weights.

## Candidate 127 — contract amendment browser E2E — 2026-12-23

- Branch: `feature/candidate-127-contract-amendment-browser-e2e-2026-12-23`; based on Candidate 126 branch; PR is to remain Draft until exact-head CI and review complete.
- Gap found: amendment creation and before/after review already had API/persistence tests, but the authenticated browser lifecycle had no direct user-flow coverage for the amendment workbench.
- Change: `tests/test_browser_e2e.py` now creates an amendment from the approved parent contract using the visible UI, verifies the published-template selection, exact approved parent-version snapshot, idempotency key, child lineage/hash and before/after diff, and proves that the parent remains approved on version 2 while the new amendment is an independent draft version 1. The pre-existing signed evidence, independent review and parent archive flow continues afterward.
- Product/API behavior: no runtime code, schema, migration, approval, archive or authorization logic changed; this candidate adds regression coverage only.
- Local checks: 45 focused contract/amendment/signature tests passed; Python compilation and JavaScript syntax checks passed. Chromium could not run locally because the Playwright browser binary is absent. Full-suite collection could not run because `psycopg` is absent; the broader non-PostgreSQL aggregate exceeded the local timeout and is not counted as passed.
- Acceptance: exact-head GitHub Actions Linux/SQLite, PostgreSQL 16, authenticated Chromium and Windows jobs must all pass; code review is still required. No Go-Live claim.
- Release gates remain open: SSO/MFA, independent security/penetration review, WORM/off-site audit, backup/restore/DR drill, monitoring/runbooks, 20+ company / 500+ user load/soak, owner decisions and UAT.

## Candidate145.1 — OCR worker CLI exit/backoff hardening — 2026-12-25

- Recovered Candidate145 exact head: `f36be1e41d5206da8c9373b7e75cce7dcd3efc52`; follow-up branch is stacked on PR #161 and must not be merged independently of its extraction queue/schema.
- Corrected `scripts/run_document_ocr_worker.py`: `--once` now returns nonzero for failed/unknown job status; polling mode backs off after idle/failed results to prevent a hot loop.
- Added isolated CLI regression tests for failure exit code, completed/idle success, failed polling backoff and unknown status. Focused local worker tests: 11 passed.
- Candidate145.1 exact-head CI and regenerated source/Windows artifacts are pending. The Candidate145.1 source patch is not a release or production-ready build.
- Existing blockers remain: intermittent SQLite combined-test behavior requires root-cause evidence; PostgreSQL 16, OCR engine, Chromium and Windows release gates must pass on the new exact head.
- GO-LIVE remains NO-GO pending independent security assessment, SSO/MFA, KMS/secret lifecycle, SBOM/provenance/signing, immutable audit/DR, 20+ company / 500+ user load/soak and business UAT.

## Candidate145.1 exact-head verification — GitHub Actions run #1698 — 2026-12-25

- Final source head for this verified build: `77010bf748df6d94032be8117edc3d627b0f824f`. Candidate145.1 PR #162 remains Draft/Open/Unmerged and is stacked on PR #161; neither this PR nor its base has been merged.
- Exact-head workflow run #1698 completed successfully with all five jobs: main tests, PostgreSQL 16 integration, authenticated Chromium browser E2E, Tesseract/Poppler OCR engine smoke, and Windows smoke/portable/installer.
- Main CI suite: 364 passed, 62 skipped, 0 failed, 2 warnings. The source archive manifest was regenerated and verified for 239 files.
- Windows CI: SQLite application tests, local launcher/API, portable EXE built and smoke-tested outside the source checkout, archive, and guided installer path all passed.
- Delivered CI artifacts from run #1698: source bundle artifact 17842462544, Windows portable artifact 17842178432, manifest artifact 17843310193. Outer and nested ZIP CRC checks passed. The extracted Windows portable manifest verified 1,513/1,513 files with zero missing and zero mismatches.
- Outer artifact SHA-256: source `e8f53684582be234461399418b4b594aa7698e23f99b95230526b42d344a52d5`; Windows portable `5c78972e9a8b1df7d1538ec2b8d40eb004eedea99030b8b299f28f552442b1b5`; manifest archive `9d8580df2268621bc7950622ffff1e1eec9ebe69991d3d7fe89f181b5e848fe9`.
- Extracted source `MANIFEST.sha256` has 239 entries and verifies. The tracked manifest in the Git branch still needs synchronization with this generated manifest; CI regenerates it in the source/build workspace. This is a repository bookkeeping follow-up, not a byte mismatch in the distributed source artifact.
- Windows portable scope remains SQLite/loopback/single-machine demo. Tesseract, Poppler, traineddata and the separate OCR worker are not bundled into the EXE. The portable README correctly labels Candidate145.1 and states this limit. No production or Go-Live readiness is claimed.
- The earlier combined local auth/commercial/OCR worker suite passed 53 tests in one controlled run. Earlier intermittent SQLite stalls were not reproduced in that final run or CI, but their original root cause has not been conclusively identified.
- This is evidence for Candidate145.1 only; it does not resolve the independent PR #157/#159 migration-sequence integration issue or the PR #160 migration-history guard dependency.

## Release and integration gates still open

- Synchronize the tracked `MANIFEST.sha256` with the generated 239-file manifest and validate an ordinary clean clone without regeneration.
- Reconcile branch ordering: PR #157 adds migration 044 for supplier CSV while the OCR chain uses migration 045 and omits that 044; incorporate the migration catalog protection from PR #160 into the reviewed integration chain. Never renumber or edit an applied migration.
- Root-cause and regression-proof the intermittent SQLite startup lock reports.
- Keep production GO-LIVE blocked until independent security assessment, SSO/MFA, KMS/secret lifecycle, SBOM/provenance/signing, WORM/off-host audit, DR restore, 20+ company / 500+ user load/soak and business UAT evidence are complete.


## Checkpoint — Candidate148 OCR service identity hardening — 2026-12-25

### Source recovery and base
- Retrieved the exact Candidate145.3 source bundle from GitHub Actions artifact for PR #164 / CI #1712, then verified outer ZIP CRC and all 252 files in the inner source manifest. Base commit: `7d0f39b1adcd6ec6c3aa428dd4d00b4d3d4fd754`.
- Candidate146/147/147.1 records in Dropbox were local-only and had no exact-head GitHub CI. Candidate148 reapplies their reviewed service-identity work to the recoverable Candidate145.3 source; it does not change `main` and is not yet a remote PR/commit.

### Implementation
- Added `document_ocr_worker` as an exclusive low-privilege company role. SQLite creation/upgrade preserves old memberships and accepts the role.
- OCR queue claim, lease renewal, completion, failure and pinned source read now require exactly the service role. Specialist enqueue/status and human manager review remain separate.
- Worker audit actor email now comes from the active database identity, not `HOLDING_SMART_DOCUMENT_WORKER_EMAIL`. PostgreSQL resolver is a SECURITY DEFINER function owned by `holding_auth_lookup`, with `PUBLIC` execution revoked and `holding_app` execution granted.
- Added migrations 046 and 047; fresh integrated order is 043 → 044 → 045 → 046 → 047. Do not backfill any missing lower migration on a database with a later applied version. Inspect `schema_migrations`; use a new reviewed forward-only migration if needed.

### Local verification (clean process exits)
- `tests/test_auth.py`: 16 passed.
- `tests/test_document_ocr_worker.py`: 8 passed, including an audit-persistence test proving the spoofed environment email is ignored and specialist claim is denied.
- `tests/test_migration_runner_policy.py` + `tests/test_release_manifest.py`: 13 passed.
- `tests/test_document_extraction.py` + `tests/test_run_document_ocr_worker.py` + `tests/test_document_reconciler_worker.py`: 16 passed in separate/clean runs after adding the CLI-context email regression.
- Combined earlier run showed 35 progress markers but timed out during process shutdown; it is not counted as an aggregate pass.
- `tests/test_requirement_traceability.py` + `tests/test_standards_register.py`: 21 passed; both validators pass. Total across individually completed focused groups: 74 tests passed.
- PostgreSQL tests have been updated for 47 migrations, canonical identity, owner and ACL checks, but local PostgreSQL/psycopg/Docker are unavailable. Candidate148 has no exact-head CI yet.
- Requirement/standards validators, Python compileall and JavaScript syntax checks passed. Regenerated strict source manifest verifies 258/258 files; `sha256sum -c MANIFEST.sha256` also reports 258/258 OK. Manifest SHA-256: `f33397bddc13512c172630af8112ee9a942ace0dd16679e5eb723f187ed42f4e`.
- Candidate148 source and handover bundle were generated and independently checked: inner source ZIP CRC passed; extracted source Manifest verified all 258 files; delivery ZIP CRC and SHA-256 sidecars passed. Bundle SHA-256: `70dd475987781634ab5d11a68f9d875ad27e9bade06d84c8d7862fa763754e52`; source ZIP SHA-256: `56b9e42268c4abc0dd6c440b19a955914c3df773c691a95544d0c58f804bcf02`. These binary artifacts are in this conversation workspace only; Dropbox contains text checkpoints only.
- No Candidate148 branch/commit/PR or exact-head GitHub Actions run was created. Candidate145.3 PR #164 remains Draft/Open/Unmerged and main was not changed.
- Progress denominator clarification: R242 revision 2 (2026-11-19) recorded a prior estimate of 43.75% with 40–48% uncertainty, but the same source says PMIS/system-of-record is UNKNOWN, WBS/control-account dictionary is OPEN and EVM method is NOT APPROVED. Treat 43.75% only as a historical estimate, not a refreshed or independently evidenced current completion percentage.

### Release boundary
- Candidate145.3 CI #1712 is evidence only for Candidate145.3, not Candidate148.
- Candidate148 is local implementation/test candidate, not merged and not production-ready. GO-LIVE remains NO-GO pending exact-head CI, PostgreSQL migration/ACL execution, tenant key isolation, malware scan/quarantine, independent security and OCR accuracy review, SSO/MFA, KMS/secret lifecycle, SBOM/provenance/signing, load/soak, backup/DR and manual UAT.


## Candidate161 — اتصال هویت بازبین امضای قرارداد به نشست PostgreSQL — 2026-12-27

- بازبینی سورس Candidate160 نشان داد migration کاتالوگ در 047 متوقف است و فایل `048_contract_signature_review_identity_guard.sql` در سورس وجود ندارد؛ در حالی‌که Dropbox Paper revision 28 برای Candidate159 به migration 048 اشاره می‌کند. باینری و SQL دقیق Candidate159 rev2 در منابع قابل دسترس این نوبت پیدا نشد.
- Candidate161 یک implementation forward-only تازه برای migration 048 اضافه کرد؛ ادعای بازیابی یا تطابق byte-for-byte migration گمشده قبلی ندارد. فایل‌های migration 021 و 047 تغییر نکرده‌اند.
- Trigger امضای قرارداد اکنون `reviewed_by` و `company_id` را به signed user/company session متصل می‌کند، canonical email را از helper محدودشده 047 می‌گیرد، فقط manager/senior_manager را مجاز می‌داند و از RLS عضویت کاربر جاری در حالت SECURITY INVOKER استفاده می‌کند.
- کنترل‌های گیت قبلی حفظ شدند: قرارداد approved/active، نسخه جاری و تأییدشده، تعلق مدرک به همان قرارداد/شرکت/نسخه، استقلال بازبین از ثبت‌کننده و قفل قرارداد.
- تست PostgreSQL integration برای direct-SQL forged reviewer identity، specialist role denial و canonical email insert افزوده شد؛ تست catalog و CI preflight از migration 047 به 048 به‌روزرسانی شدند.
- Migration chain محلی اکنون 48 فایل است. PostgreSQL runtime، direct-SQL migration test و restore database در این محیط اجرا نشده‌اند؛ Docker/psycopg در دسترس نبودند و exact-head CI نیز هنوز اجرا نشده است.
- هشدار checksum: اگر هر پایگاه داده‌ای قبلاً فایلی با نام migration 048 را ثبت کرده باشد، checksum آن باید با محتوای Candidate161 مقایسه شود. migration runner روی mismatch باید fail-closed متوقف شود؛ بدون تطبیق تاریخی و تصمیم DBA، upgrade اجرا نشود.
- Candidate161 هنوز local-only است؛ GitHub branch/commit/PR/exact-head CI ندارد؛ main تغییر نکرده است. Candidate149 PR #168 / run #1749 آخرین مرجع CI دقیق معتبر است.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED`.
- آزمون محلی با پایان تمیز: migration runner policy **9 passed**؛ قرارداد و امضا **36 passed**؛ traceability/standards/release-manifest **26 passed**؛ مجموع گروه‌های جداگانه **71 passed**. `compileall`، YAML parse، requirement traceability (32 sections/18 requirements/14 UAT/22 candidate records/16 CI evidences) و standards register (36 standards/21 controls/10 decisions/9 gates) موفق‌اند.
- آزمون direct-SQL PostgreSQL جدید، Full pytest و runtime Docker/PostgreSQL در این محیط اجرا نشده‌اند؛ `psycopg`, Docker CLI و PostgreSQL tools در PATH نیستند.


## Candidate163 — مقاوم‌سازی جمع‌آوری تست‌های PostgreSQL — 2026-12-27

- ده ماژول تست PostgreSQL اکنون `pytest.importorskip("psycopg")` را پس از import pytest و قبل از psycopg/submoduleها اجرا می‌کنند. نبود درایور در محیط SQLite-only دیگر مانع collection کل مجموعه نمی‌شود؛ CI دارای PostgreSQL همچنان آن‌ها را collect/execute خواهد کرد.
- تست AST مستقل `tests/test_pg_collection_policy.py` وجود guard را در ماژول‌های PostgreSQL کنترل می‌کند.
- قبل از تغییر، collection با 10 خطای `ModuleNotFoundError: psycopg` شکست می‌خورد. پس از تغییر، اجرای اولیه full pytest پس از guard از مرحله collection گذشت (448 مورد و 11 skip در آن اجرا) ولی timeout شد؛ اجرای نهایی `pytest --collect-only -vv` پس از افزودن تست AST policy با exit code صفر، 449 تست را در 1.81 ثانیه جمع‌آوری کرد.
- اجرای هدفمند مستقل: **66 passed** در policy/integrity/documents/migration/traceability/standards/release-manifest. یک warning مربوط به فایل ZIP تکراری در تست منفی است.
- اجرای کامل pytest تا مهلت ابزار تکمیل نشد؛ خروجی verbose تا حدود 9% پیش رفت و روی تست تجاری طولانی timeout شد. به‌عنوان PASS کامل ثبت نمی‌شود. تلاش pip برای نصب psycopg به‌علت نبود DNS/network ناموفق بود؛ Docker و PostgreSQL محلی نیز در دسترس نبودند.
- Candidate163 local-only است. GitHub branch/PR/exact-head CI ایجاد نشده و `main` تغییر نکرده است. `GO-LIVE = NO-GO`; درصد کلی `NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.


## Candidate165 — آزمون fail-closed تولید PDF فارسی با audit اثرات پایدار — 2026-12-27

- Candidate165 روی سورس Candidate164 ساخته شد؛ helper کنترل‌شده برای import وابستگی‌ها اضافه شد و endpoint بسته مفقود را دقیق‌تر در پاسخ 503 معرفی می‌کند؛ schema/migration تغییر نکرد.
- آزمون قبلی که فقط نبود `arabic-reshaper` را شبیه‌سازی می‌کرد، به دو شاخه مستقل تبدیل شد: نبود `arabic_reshaper` و نبود `bidi/python-bidi` در حالی‌که reshaper در شاخه تستی به‌صورت stub موجود است.
- آزمون پیش/پس از درخواست تعداد write-intentهای همان قرارداد و audit eventهای `contract.document_generated` را مقایسه می‌کند؛ علاوه بر فهرست اسناد و هدر intent، عدم ایجاد اثر پایدار را کنترل می‌کند.
- تست هدفمند دو شاخه: 2 passed. صحت PDF فارسی واقعی با این تست ادعا نمی‌شود؛ dependencies واقعی RTL در runtime موجود نیستند.
- اجرای سراسری یکپارچه pytest هنوز قابل‌اعتماد/کامل تأیید نشده است: در دو اجرای جدا timeout در تست‌های متفاوت دیده شد، در حالی‌که پیشوند 30 تست شامل auth و audit در یک اجرای مستقل 30/30 پاس شد. Full-suite pass ثبت نمی‌شود.
- اجرای `tests/test_document_generation.py + tests/test_pdf_generation.py`: 19 passed، 3 skipped (دو سناریوی PDF واقعی و یک ماژول تست PDF نیازمند arabic-reshaper). آزمون 50 موردی document-generation + documents دست‌کم 40 مورد را گذراند اما در پنجره 100 ثانیه‌ای هنگام گردش طولانی آرشیو اسناد timeout شد؛ aggregate pass ثبت نشده است. 451 test collected در 2.05 ثانیه؛ validators و compileall PASS؛ Manifest 277/277 verify شد.
- Candidate165 local-only است؛ branch/PR/exact-head CI ندارد و `main` untouched است. schema/migration تغییر نکرد. ZIP باینری در Dropbox بارگذاری نشده؛ این checkpoint متنی است. `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED`.


## Candidate168 — جداسازی شبکه ClamAV و smoke واقعی EICAR — 2026-12-30

- سرویس clamav فقط به شبکه bridge اختصاصی malware_scan متصل شد؛ holding-smart روی شبکه default و malware_scan قرار گرفت. دیگر سرویس‌ها به‌طور پیش‌فرض عضو شبکه scanner نیستند. پورت 3310 روی host منتشر نشده و network برای FreshClam egress محدود نشده است.
- اسکریپت scripts/smoke_clamav_live.py از حافظه یک payload پاک و سپس امضای آزمایشی EICAR را به ClamD می‌فرستد؛ هیچ فایل یا سندی ثبت نمی‌شود. تست‌های harness و Compose به suite افزوده شدند.
- Candidate167 از Dropbox بازسازی شد: 272 متن فایل با SHA-256 manifest تطبیق داشت، پنج مورد از blobهای Candidate149 با SHA-256 مطابق manifest بازیابی شد و Noto font نیز با hash اصلی تطبیق داده شد. فایل tests/test_postgres_integration.py پس از معکوس‌سازی mojibake با SHA-256 اصلی Candidate167 بازیابی شد. فقط README.md و docs/NEXT_TASK.md به‌علت محدودیت استخراج متنی در Manifest جدید hash شدند.
- Docker daemon و ClamAV engine/EICAR واقعی در محیط authoring اجرا نشده‌اند؛ smoke واقعی هنوز open است. هیچ migration/schema تغییر نکرد. GO-LIVE = NO-GO.


## Candidate168 repair — 2026-12-30

- شکست اولیه PostgreSQL CI #1751 بررسی شد. آزمون OCR worker فهرست مهاجرت‌ها را تا 047 انتظار داشت، درحالی‌که migration 048 contract signature review identity guard نیز در زنجیره وجود دارد؛ assertion به ترتیب 046/047/048 اصلاح شد.
- فایل tests/test_postgres_integration.py از خروجی متنی Dropbox با معکوس‌سازی Latin-1/UTF-8 mojibake به بایت‌های اصلی برگردانده شد و SHA-256 آن دقیقاً با Manifest Candidate167 برابر شد: 31dd923512cdd89ed89e504342c0e4a3c52eff5018aceb7de6757e87fda8b101. این بازیابی، رشته‌های فارسی آزمون DOCX و template را نیز اصلاح می‌کند.
- ترتیب MANIFEST.sha256 به ترتیب codepoint پایدار اصلاح شد. اجرای مجدد CI روی commit بعدی برای تأیید کامل لازم است.


## Candidate168 repair 2 — host secret preflight و Windows compatibility — 2026-12-30

- CI run #1751 نشان داد host-secret test برای فایل با mode 0000، به‌علت permission denied، کد secret_open_failed می‌گیرد؛ validator اکنون lstat را پیش از open اجرا می‌کند و identity فایل را با fstat پس از open تطبیق می‌دهد تا mode نامعتبر و race تعویض فایل fail-closed بماند.
- worker session-token reader اکنون در همه سیستم‌عامل‌ها symlink را با lstat رد می‌کند و device/inode را پس از open تطبیق می‌دهد؛ این پوشش برای Windows مهم است که O_NOFOLLOW در آن موجود نیست.
- تست sticky-bit 01777 فقط در میزبان‌های POSIX اجرا می‌شود؛ تست permissive POSIX mode نیز در Windows skip می‌شود، زیرا mode bits همان معنای POSIX را ندارند. اعتبارسنجی runtime واقعی همچنان در کانتینر Linux انجام می‌شود.
- CI run #1752 باید نسخه اصلاح‌شده را تأیید کند؛ تا آن زمان این تغییرات هنوز verified محسوب نمی‌شوند.


## Candidate168 repair 3 — PostgreSQL template lifecycle regression — 2026-12-30

- CI run #1752 isolated the remaining PostgreSQL failure to a legacy integration test that sent `is_official=true` directly to `TemplateCreate`. The current API schema intentionally uses `extra="forbid"` and does not accept a client-controlled official flag; a company template becomes official only after DRAFT → REVIEW → APPROVED → PUBLISHED with an independent manager and senior-manager publisher.
- The integration test now verifies that the legacy checkbox is rejected with HTTP 422, then creates the template through the supported workflow, approves it with the separate legal manager, publishes it with the independent senior manager, and only then creates a contract from the immutable published snapshot. This aligns the test with the existing security design; production route logic is not weakened.
- Candidate168 commit e9203c3b1ea657b5ccad6b7cf53b426c964f787c contains the secret-file/Windows fixes. CI run #1753 is evaluating that head; the template-lifecycle correction is committed as a follow-up and requires another exact-head run.


## Candidate168 repair 4 — CI secret file permission order — 2026-12-30

- CI run #1753 reached hardened OCR worker runtime smoke and failed before container build because the workflow changed secret-file ownership to UID/GID 10001 using `sudo chown`, then attempted `chmod 0400` as the unprivileged runner. The owner change correctly removed the runner's ability to chmod the file; the workflow now uses `sudo chmod 0400` after `sudo chown`.
- The smoke still verifies exact `10001:10001:400` metadata and then runs host-side validator, Docker OCR worker runtime validator and invalid-session exit-code check. This workflow repair is committed for exact-head CI revalidation; run #1754 is testing the prior workflow version.


## Candidate168 repair 5 — ClamAV live EICAR in exact-head CI — 2026-12-30

- CI اکنون پس از بالا آمدن API، تا ۱۵ دقیقه منتظر verdict پاک از ClamAV روی شبکه خصوصی malware_scan می‌ماند؛ سپس `python -m scripts.smoke_clamav_live` را داخل کانتینر API اجرا می‌کند. این smoke از ClamAV واقعی، signature database آماده، یک نمونه پاک و EICAR استفاده می‌کند و هیچ فایل/سند تستی را ثبت نمی‌کند.
- در صورت unavailable بودن daemon، آماده‌نشدن signature database یا عدم تشخیص EICAR، job تست شکست می‌خورد و log سرویس ClamAV چاپ می‌شود. نتیجهٔ اجرای exact-head پس از تکمیل run بعدی ثبت می‌شود.


## Candidate168 repair 6 — اجرای host secret preflight با دسترسی لازم — 2026-12-30

- CI run #1755 تأیید کرد که `sudo chown` و `sudo chmod` اکنون فایل را با UID/GID 10001 و mode 0400 می‌سازند، اما اجرای validator با کاربر runner به‌درستی به‌دلیل unreadable بودن فایل برای runner با `secret_open_failed` متوقف می‌شود.
- host-side metadata/content preflight اکنون با `sudo` و همان Python انتخاب‌شده اجرا می‌شود تا فایل 0400 را بخواند و مالکیت/گروه/حالت/محتوا را بررسی کند. اثبات دسترسی واقعی حساب 10001 همچنان در مرحلهٔ بعدی و از داخل کانتینر محدودشدهٔ OCR Worker انجام می‌شود؛ آن runtime gate حذف نشده است.


## Candidate168 repair 7 — Dockerfile OCR cache incompatibility — 2026-12-30

- Exact-head CI #1757 موفق شد: pytest، PostgreSQL، Browser، OCR، ClamAV live EICAR و host secret preflight عبور کردند؛ اما ساخت Dockerfile.ocr-worker در انتهای pip install شکست خورد، چون Dockerfile همزمان `PIP_NO_CACHE_DIR=1` را تنظیم می‌کرد و سپس `pip cache purge` را اجرا می‌کرد. pip با پیام `pip cache commands can not function since cache is disabled` خارج شد.
- فرمان purge حذف شد، زیرا با cache غیرفعال اصلاً cache قابل purge وجود ندارد. تست Compose profile اکنون وجود `PIP_NO_CACHE_DIR=1` و نبود `pip cache purge` را کنترل می‌کند. این repair در یک commit جدید انجام شد و full exact-head CI باید دوباره اجرا شود.


## Candidate168 repair 8 — تشخیص tmpfs mode در mountinfo — 2026-12-30

- اجرای #1758 با موفقیت Dockerfile.ocr-worker را ساخت و کانتینر را با UID 10001، root read-only، CapEff صفر، NoNewPrivs=1، pids=64، memory=1GiB، CPU=1 و tmpfs قابل نوشتن 256MiB راه‌اندازی کرد؛ تنها validator به علت نبود field اختیاری mode= در mountinfo خطای tmp_mount_not_hardened_tmpfs داد، در حالی که stat() مجوز واقعی /tmp را 01777 نشان می‌داد.
- parser اکنون mode= را هرگاه kernel گزارش کند اعتبارسنجی می‌کند؛ اگر گزارش نشود، کنترل همچنان به stat() واقعی و probe نوشتن فایل متکی است. تعداد گزینه‌های mode تکراری یا مقدار ناسازگار همچنان رد می‌شود. هیچ گیت noexec/nosuid/rw/size یا مجوز واقعی حذف نشده است.
- یک regression test اضافه شد که mountinfo فاقد mode را با directory mode مؤثر 01777 قبول کند؛ تست قبلیِ mode=1775 همچنان fail-closed است. این اصلاح نیازمند اجرای مجدد exact-head CI است.


## Candidate171 — اتصال‌های PostgreSQL با Pool محدود — 2027-01-01

### والد و شواهد معتبر
- Candidate170 parent code: 691ca248433efab9b49f72d55f66cf6d61a9688a؛ CI #1860 / run 53042218952 exact-head success، هر پنج job موفق.
- آزمون Candidate170: 50 کاربر و 50 شرکت؛ 50 قرارداد + 50 تأمین‌کننده ثبت شد؛ 100 درخواست cross-tenant با HTTP 403 مسدود شد. P95: ورود 1385.46ms، ایجاد قرارداد 1027.34ms، ایجاد تأمین‌کننده 1038.04ms.
- این نتیجه ظرفیت 50 کاربر را در smoke test ثابت می‌کند، نه SLA/500+ user load یا soak را.

### اصلاح Candidate171
- ممیزی source نشان داد PostgresConnection پیش‌تر برای هر درخواست psycopg.connect جدید می‌ساخت. Pool محدود process-local به مسیر API افزوده می‌شود.
- مقادیر پیش‌فرض هر API process: min=2، max=30، max_waiting=500، acquisition timeout=20s.
- explicit URLs در provisioning/maintenance pooled نمی‌شوند. هر pool روی shutdown از ASGI lifespan بسته می‌شود.
- connection پس از commit/rollback به pool برمی‌گردد؛ pool exhaustion با HTTP 503 و database_pool_exhausted گزارش می‌شود؛ هیچ retry خودکاری برای عملیات write انجام نمی‌شود.
- Compose و .env.example تنظیمات pool را ارائه می‌کنند. سقف کل اتصال با worker count ضرب می‌شود و باید برای maintenance/admin/other clients headroom باقی بماند.
- unit tests برای bounds و return/rollback و integration test PostgreSQL برای reuse/bounded connections اضافه شدند.

### وضعیت انتشار و کار بعدی
- Candidate171 هنوز CI exact-head ندارد؛ هیچ test result این نسخه pass اعلام نشده است. PR #172 باید stacked روی Candidate170 باشد؛ main untouched بماند.
- گام‌های بعدی: full exact-head CI، concurrency smoke در 50 سپس 100 کاربر، مشاهده wait/timeout/p95/p99 و سپس load/soak واقعی 500+ کاربر در staging.
- SSO/MFA، TLS/KMS/secret rotation، independent security/pentest، SBOM/provenance/signing، backup/restore/DR، quarantine retention policy، فارسی/حقوقی UAT و owner sign-off باز هستند.
- GO-LIVE = NO-GO؛ overall_progress_percentage = NOT CERTIFIED تا تصویب WBS وزن‌دار و baseline قابل‌سنجش.



## Candidate171 — Final exact-head acceptance record — 2027-01-01

- Current tested code HEAD: `58c9ae8ca8c5264150915852b3f959f869ce6321`.
- GitHub Actions CI #1868 / run `53045871377`: **SUCCESS, 5/5 jobs**.
- PostgreSQL 16 integration and explicit connection-pool reuse/bounds test: PASS.
- 100 authenticated users / 100 separate company scopes: 100 contracts + 100 suppliers = 200 successful concurrent writes; 200 cross-tenant read attempts denied with HTTP 403.
- P50/P95 client latency in ms: login 1322.91/1887.20; contract create 690.48/766.27; supplier create 548.58/718.95; cross-tenant denial 614.12/680.16.
- Full pytest, dashboard/UI regression and Node syntax checks: PASS.
- Docker images, PostgreSQL Compose runtime, ClamAV clean/EICAR live smoke and hardened OCR-worker runtime: PASS.
- Windows SQLite tests, auto-port launcher, Portable EXE, out-of-checkout EXE smoke and guided installer: PASS.
- Authenticated Chromium Browser E2E and OCR engine smoke: PASS.
- GitHub artifacts from exact HEAD #1868: source bundle ID 18361434903; Windows Portable ID 18362762657; source manifest ID 18363625576. Artifact expiry 2027-01-30.
- Downloaded archives were CRC-tested. Source bundle: 290 manifest rows checked, zero missing/hash mismatch. Windows Portable package: 1,521 SHA256SUMS entries verified, zero failures.
- Source ZIP SHA-256: `633bb3a11099f7bff45cb0ab5cf2962b767187a8d45ed6d8b96cf095223d899d`.
- Windows Portable ZIP SHA-256: `c3206f590ae5691e26879dd2e77bf1611f5134ba675f81d432c4afbd8ab01944`.
- The Paper final handover record is stored at Dropbox `05_Final_Handover`. Binary ZIPs are downloadable conversation artifacts and GitHub CI artifacts; they have not been uploaded as binary files into Dropbox.
- PR #172 remains Draft/Open/Unmerged; main is untouched.
- The 100-user test is a smoke gate, not proof of 500+ production capacity or soak. Staged 250/500+ load and multi-hour soak, production topology sizing, independent security review/pentest, SSO/MFA, TLS/KMS, backup/restore/DR, Persian legal/commercial UAT and organizational sign-off remain release gates.
- `GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` until a weighted WBS baseline and acceptance evidence are approved.

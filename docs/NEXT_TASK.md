# NEXT TASK — Candidate176 final verification — 2027-01-01

- Last fully verified code/test head: \`c41bd3aebadb5b8980717a1165dc6c8046818b65\`, branch \`feature/candidate-176-controlled-supplier-xlsx-import-2027-01-01\`.
- Exact-head GitHub Actions CI #1902 / run \`53190893729\`: **SUCCESS 5/5**. Linux 538 passed/68 skipped; Windows 519 passed/87 skipped; PostgreSQL 16, authenticated Browser E2E and OCR engine smoke passed. Linux Docker Compose, ClamAV/EICAR and hardened OCR worker runtime passed.
- Candidate176 adds bounded one-visible-sheet formula-free XLSX supplier import to the existing encrypted tenant-scoped CSV import ledger; no migration or schema change. CSV endpoint and filename compatibility are preserved; the CSV and XLSX endpoints now explicitly reject each other's file type.
- PR #177 remains Draft/Open/Unmerged; do not merge without explicit approval. main was checked unchanged at \`8253e844975cab34b90dc2a7732295f882aa87ce\`.
- Exact-run artifacts: Source ID \`18422880189\`; Windows Portable ID \`18421799954\`; Source manifest ID \`18422216871\`. Outer and inner hashes are in \`docs/PROJECT_CHECKPOINT.md\` and Dropbox Paper.
- Source manifest: 297/297 source files match. Windows Portable: CRC PASS and 1745/1745 internal SHA-256 checks pass. The Portable build is a single-machine SQLite/localhost evaluation package only.
- Artifact retention ends 2027-01-31. Binary ZIPs are available in this handover output; Dropbox Paper stores status, artifact IDs and hashes. Binary ZIP uploads to Dropbox must not be claimed unless separately verified.

## Next execution gates — in order
1. Run isolated PostgreSQL 501+ synthetic-tenant workload using the real maximum replicas × workers-per-replica topology; record resource ceilings, queue/pool pressure, latency, errors and tenant-isolation denials.
2. Run multi-hour soak and recovery/failover/retry/idempotency scenarios; determine production pool sizing only from the approved deployment topology.
3. Complete independent security review, SSO/MFA, TLS/KMS and secrets rotation, backup/restore/DR, retention/quarantine approval, Persian legal/commercial UAT, accessibility and organizational acceptance.
4. Keep MR-017 PARTIAL until legacy XLS, broader mappings, contract imports and cross-domain reconciliation are accepted; never infer source-system mappings or merge records automatically.
5. Keep GO-LIVE = NO-GO until each release gate has recorded evidence and authorized sign-off.

Overall project percentage remains NOT CERTIFIED until the holding approves a weighted WBS and acceptance baseline.

---

# NEXT TASK — Candidate175 final verification — 2027-01-01

- Latest verified branch before this documentation commit: `feature/candidate-175-replica-worker-pool-budget-2027-01-01`, HEAD `9b3f3c00841a45bccd8d452768f265c72a957506`.
- Exact-head CI #1893 / run `53181571961`: **SUCCESS 5/5**; Linux 533 passed/68 skipped, Windows 514 passed/87 skipped, PostgreSQL 16 concurrency smoke, Browser E2E and OCR engine smoke all passed.
- Exact-run artifact IDs: Source `18418194791`; Windows Portable `18418079940`; Source manifest `18418682627`. Outer and extracted inner SHA-256 receipts are in the Candidate175 final verification section of `docs/PROJECT_CHECKPOINT.md`.
- Windows Portable is single-machine SQLite/localhost only. 250-user concurrency remains a single-TestClient-process smoke, not 501+ or multi-worker capacity certification.
- PR #176 remains Draft/Open/Unmerged; no merge to Candidate174 or `main`. Do not merge without explicit authorization.
- GitHub artifact retention ends 2027-01-31. Binary ZIPs are in the direct handover output; Dropbox Paper contains the verified receipt/hashes, not the binary ZIPs.

## Immediate next execution gates
1. Run isolated 501+ user PostgreSQL staging using the actual maximum replicas × workers-per-replica topology and synthetic tenants.
2. Run a multi-hour soak and capture resource, connection, queue, latency, idempotency and tenant-isolation evidence.
3. Complete independent security review, SSO/MFA, TLS/KMS/secrets lifecycle, backup/restore/DR, approved retention/quarantine, Persian legal/commercial UAT, accessibility and organizational sign-off.
4. Keep `GO-LIVE = NO-GO` until these gates are evidenced and accepted. Do not invent an overall completion percentage without an approved weighted WBS.

---

# NEXT TASK — Candidate175 — 2027-01-01 — authoritative continuation point

## Verified current source and exact-head CI
- Candidate175 branch: `feature/candidate-175-replica-worker-pool-budget-2027-01-01`.
- Verified HEAD: `6bf2f5f865885b4f71dab0c634deb348cc1b7449`.
- PR #176 is Draft/Open/Unmerged and is stacked on Candidate174 at `c02cdb8f2a1e33dfceef472dce4071266e0eeb39`. No merge was performed; `main` is unchanged.
- Exact-head CI #1892 / run `53180483353`: **SUCCESS 5/5 jobs**.
- Linux pytest: 533 passed, 68 skipped, 3 warnings. Windows SQLite pytest: 514 passed, 87 skipped, 3 warnings. PostgreSQL 16 integration, authenticated Browser E2E, OCR engine smoke, Windows launcher/Portable and guided installer smoke all passed.
- Exact-run source archive: 310 ZIP entries; regenerated strict manifest verified 296 files with zero missing/hash mismatch. Exact-run Windows Portable: 1,527 ZIP entries; internal SHA256SUMS verified 1,521 files with zero mismatch. Exact-run artifact IDs and SHA-256 digests are recorded in the Candidate175 checkpoint section in `docs/PROJECT_CHECKPOINT.md`.
- Candidate175 changes only pre-deployment operator input for PostgreSQL pool budgeting: `--max-workers N` remains supported; alternative `--max-replicas R --workers-per-replica W` derives total processes as R × W and reports topology in JSON. Invalid/partial/conflicting values are rejected. No schema, runtime pool default or deployment topology changes.
- PostgreSQL concurrency smoke remains 250 users/250 companies in a single TestClient process: 500 successful contract/supplier writes, 500 cross-tenant denials, peak pool connections 30, zero pool errors, final waiters zero. It is not a 501+ user or multi-worker production certification.
- Windows Portable is limited to single-machine SQLite/localhost evaluation.

## Next tasks — in order
1. Keep the exact-run #1892 evidence and artifacts together. Verify the SHA-256 values in `docs/PROJECT_CHECKPOINT.md` before any handoff; GitHub artifact retention expires 2027-01-31. Binary upload to Dropbox must be separately confirmed before claiming it was saved there.
2. Stage a 501+ user workload only in isolated PostgreSQL staging with intended multi-worker topology, synthetic tenants and explicit maximum replica/worker counts. Record database settings, app process counts, connection budget, CPU/RAM, latency, errors, queue pressure and cross-tenant isolation.
3. Run a multi-hour soak test and validate retry/idempotency, connection exhaustion and recovery behavior.
4. Complete security review/pentest, SSO/MFA, TLS/KMS/secrets rotation, backup/restore/DR, approved retention/quarantine, Persian legal/commercial UAT, accessibility and organizational sign-off.
5. Do not mark production GO-LIVE or 500+ capacity certified until all evidence gates are accepted. Do not invent an overall progress percentage; no approved weighted WBS/acceptance baseline is currently available.

`GO-LIVE = NO-GO`.

---

# NEXT TASK — Candidate173 — 2027-01-01 — authoritative checkpoint

## Latest verified source and CI
- Candidate173 branch: `feature/candidate-173-pool-telemetry-2027-01-01`.
- Current baseline HEAD before this documentation-only checkpoint: `76fd59bee009ba672dffdd4392c345dd0a5b4abf`.
- Exact-head GitHub Actions CI #1880 / run `53168412733`: **SUCCESS, 5/5 jobs**. This includes Linux tests, Windows smoke/Portable, PostgreSQL 16 integration, authenticated Browser E2E, and OCR engine smoke.
- Linux full pytest: 510 passed, 68 skipped, 3 warnings. Windows SQLite suite: 491 passed, 87 skipped, 3 warnings.
- PostgreSQL concurrency smoke: 250 authenticated identities / 250 separate companies; 250 contract + 250 supplier writes (500 total) succeeded; 500 cross-company reads were denied with HTTP 403. Pool max_size=30, peak observed connections=30, pool error delta=0; peak observed waiting requests: login 40, contract create 10, supplier create 10, cross-tenant denial 11. Final waiting snapshot=0; PostgreSQL max_connections=100.
- These 250-user results are single-TestClient-process CI smoke/load results, not a production SLA or multi-worker capacity certification. The harness supports up to 600, but 501+ users and multi-hour soak have NOT been run.
- CI #1880 source manifest: 292 files; Windows Portable SHA256SUMS: 1,521 files; all verified. Exact-run ZIP SHA-256 values and artifact IDs are recorded in Dropbox Paper revision 17 and PR #174.

## Current branch / PR boundary
- PR #174: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/174 — Draft/Open/Unmerged, stacked on Candidate172. Do not merge without explicit authorization; `main` remains unchanged.
- Candidate173 changes add per-phase PostgreSQL pool telemetry and correct the Windows Portable reusable guide to remove stale Candidate169 identity. Candidate173 did not change DB schema/migrations.
- Windows Portable is a single-machine SQLite/localhost evaluation package, not multi-company organizational hosting.

## Next execution sequence
1. Complete this checkpoint/documentation commit and rerun exact-head CI; verify all five jobs and build fresh artifacts from that same HEAD.
2. Arrange an isolated PostgreSQL staging environment with the intended multi-worker topology and approved synthetic data, then run the 501-user profile; record worker count, pool sizing, PostgreSQL max_connections, CPU/RAM, queue pressure, errors and latency.
3. Execute multi-hour soak with representative traffic mix and verify pool exhaustion, retry/idempotency behavior, memory/CPU, database connection headroom, and cross-tenant isolation.
4. Review/optimize elevated concurrent login latency and observed pool queue depth using instrumentation before setting any performance target; no SLA is currently approved.
5. Complete independent security review/pentest, SSO/MFA, TLS/KMS and secret lifecycle/rotation, backup/restore/DR, approved retention/quarantine policy, Persian legal/commercial UAT, accessibility, and organizational acceptance.
6. Do not mark production GO-LIVE or claim 500+ user capacity until the above evidence and signed acceptance gates exist.

## Delivery/storage checkpoint
- Exact #1880 Source ZIP, Windows Portable ZIP, Manifest and SHA256 list exist as verified handover files in the current ChatGPT delivery workspace; Windows Portable ZIP and source bundle are downloadable from the current conversation response.
- Dropbox Paper checkpoint is saved and read back at revision 17. Binary ZIP uploads to Dropbox are NOT confirmed and must not be claimed.
- GitHub Actions exact-run artifacts from #1880 expire 2027-01-31; preserve the verified handover package in the approved archive before expiry.

`GO-LIVE = NO-GO`. The overall project percentage remains `NOT CERTIFIED` until an approved weighted WBS and acceptance baseline exist. Candidate173's test/telemetry/documentation slice passed CI; this is not completion of the whole holding software.

---

# NEXT TASK — Candidate169 — 2026-12-31 — code HEAD b3db07b47228249c01949495d51753f7922bdf33

## Current evidence
- Latest fully successful exact-run: CI #1832 / ID `52990010475`, 5/5 jobs. Source manifest 287/287 and Portable checksums 1,515/1,515 passed. Verified handover `/mnt/data/HoldingSmart_Candidate169_CI1832_Handover.zip`, SHA-256 `9a4cbe15c4e962b6439a5dfb312f782dd7dcdeca54caa737d1ce5c1340d41edb`.
- Current code HEAD: `b3db07b47228249c01949495d51753f7922bdf33`. CI #1849 / ID `52991667772` is in progress for this exact commit; Browser/OCR succeeded, test/PostgreSQL/Windows pending.
- PR #170 remains Draft/Open/Unmerged on Candidate168; no merge without explicit user approval; `main` untouched.
- No database schema/migration change from current audit-hardening work.

## Next execution sequence
1. Complete exact-head CI #1849; if any failure, inspect exact logs, repair and rerun on new HEAD.
2. Download and verify source/Windows/manifest artifacts from exact successful run; verify GitHub outer digests, ZIP CRC, source manifest and Portable `SHA256SUMS.txt`; create handover receipt.
3. Finish review of `app/documents.py` batch/ZIP upload paths and every response aggregation path (207 partial result vs fail-closed 503) so no batch endpoint misreports a failed audit as successful.
4. Review report/export mutations and audit events; add rollback tests only where state changes require audit.
5. Validate multi-tenant authorization, idempotency and Postgres behavior for all new paths; retain independent security review and load/soak gates.
6. Complete SSO/MFA, TLS/KMS/secret rotation, backup/restore/DR, approved retention/quarantine policy, legal/commercial UAT and organizational sign-off.
7. Do not create quarantine vault or auto-delete orphaned encrypted objects until retention, access, tenant isolation, encryption, deletion and recovery rules are formally approved.

`GO-LIVE = NO-GO`; overall product percentage remains `NOT CERTIFIED` until a weighted WBS and acceptance baseline are approved.

---

# NEXT TASK — Holding Smart v0.9.1 — Candidate169 — 2026-12-31 (کد در حال توسعه، PR ادغام نشده)

## وضعیت و مرز تحویل
- Current code HEAD before checkpoint synchronization: `1d746ed7662a1b9987272e04062566de9423d616`.
- Latest fully successful exact-head CI: #1827 / ID `52989585973`, commit `6b299b48535364c3183fbb942b3221a068451043`, 5/5 jobs.
- Verified latest successful handover: `/mnt/data/HoldingSmart_Candidate169_CI1827_Handover.zip`, SHA-256 `53782a00e9b1550c91e9fb4046c3b23f7fedf858cbfc26e7d94971afe51297a5`. It is an evaluation package and does not contain the latest retention/extraction/document-upload regression changes.
- Current unverified code additions are in exact-head CI #1837 / ID `52990623656` on `03db003640c00b9b2571305fbfd8076f8b823a7a`; last observed: 3/5 jobs success (Browser, PostgreSQL, OCR), test and Windows still running.
- CI #1832 / ID `52990010475` on the prior retention/extraction HEAD has 4/5 jobs successful; Windows smoke still pending.
- PR #170 remains Draft/Open/Unmerged, based on Candidate168. Never merge without explicit authorization; `main` untouched.

## اولویت اجرایی بعدی
1. تکمیل CI #1837؛ در صورت شکست، دریافت log دقیق، اصلاح، refresh مانیفست و اجرای exact-head CI مجدد.
2. پس از موفقیت #1837، دریافت source/Windows/manifest artifacts از همان run و کنترل outer digest، ZIP CRC، source manifest و Windows `SHA256SUMS.txt`؛ بستهٔ قدیمی #1827 را به‌عنوان آخرین build پایدار تا آن زمان معرفی کنید.
3. تکمیل ممیزی `app/documents.py`: مسیرهای quarantine، reconciliation، `CLEANUP_PENDING`، read-after-reconnect، release lease، batch upload و ZIP import؛ حفظ object store و write-intent state machine در هر rollback.
4. مرور `app/reports.py` و export audit، و اجرای regressionهای fail-closed مربوطه در صورت وجود mutationهای DB.
5. تکمیل آزمون‌های امنیتی مستقل، tenant isolation و authorization، سپس load/soak برای 20+ شرکت و 500+ کاربر.
6. تکمیل SSO/MFA، TLS/KMS/secret rotation، backup/restore/DR، retention/quarantine policy approval و legal/commercial UAT.
7. WBS وزن‌دار و baseline پذیرش باید تصویب شوند؛ تا آن زمان درصد کل محصول را NOT CERTIFIED گزارش کنید.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — Candidate169 — 2026-12-31 (CI #1801 exact-head موفق)

## وضعیت قطعی شاخه و تحویل
- Code HEAD: `53793a024881e730713a07b2b589245120131db0`.
- Exact-head CI run #1801 / ID `52984992266`: `success`; all five jobs passed (test, PostgreSQL 16 integration, Windows smoke/Portable, authenticated Browser E2E, OCR engine smoke).
- Artifacts from this exact run: source ID `18339330015`, Windows Portable ID `18338610960`, manifest ID `18338327661`; expiry 2027-01-30. GitHub outer SHA-256 digests and inner ZIP CRCs verified.
- Source manifest 287/287 and Portable `SHA256SUMS.txt` 1,515/1,515 passed with zero mismatches/missing files. The package includes `HoldingSmart.exe`; the build guide contains run-neutral pairing instructions.
- The local handover contains Source ZIP, Windows Portable ZIP, standalone Manifest, SHA256SUMS, verification receipt and Persian Windows installation/test guide. Binary upload to Dropbox is not claimed; Paper revision 28 stores the text journal only.
- PR #170 remains Draft/Open/Unmerged, based on Candidate168. `main` is untouched; no merge is authorized.

## اولویت اجرایی بعدی
1. ممیزی تراکنشی ماژول‌های باقی‌ماندهٔ قرارداد: signature evidence/review، amendments، requests، obligations، assignments و اسناد/retention/extraction. برای هر مسیر، تراکنش دیتابیس، side effect خارجی، Idempotency و audit rollback را جداگانه بررسی و regression اضافه کنید.
2. ممیزی importهای CSV تأمین‌کننده و گزارش‌های export؛ در صورت نیاز همان fail-closed semantics را بدون شکستن رفتار replay به‌کار ببرید.
3. بازبینی مستقل PR #170 و رفع review امنیتی؛ merge فقط با مجوز صریح کاربر.
4. تکمیل گیت‌های استقرار سازمانی: SSO/MFA، TLS/KMS و rotation اسرار، backup/restore/DR، pentest مستقل، load/soak برای 20+ شرکت و 500+ کاربر، UAT حقوقی/تجاری و sign-off.
5. تعیین تکلیف Quarantine Vault فقط پس از تصویب رسمی retention، نقش‌های مجاز، tenant isolation، encryption/KMS، حذف/بازیابی و audit؛ تا آن زمان payload آلوده نگهداری نمی‌شود.
6. تصویب WBS وزن‌دار و معیار پذیرش قابل سنجش؛ تا آن زمان درصد کل محصول را NOT CERTIFIED گزارش کنید.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

---

---


# NEXT TASK — Holding Smart v0.9.1 — Candidate167 — 2026-12-29

## Candidate167 — اسکن بدافزار فایل‌های قرارداد قبل از ذخیره
- ماژول `app/malware_scan.py` از ClamD `INSTREAM` استفاده می‌کند و داده را بدون فایل موقت در chunkهای 64KiB به daemon می‌فرستد.
- production/staging به‌صورت پیش‌فرض اسکن اجباری دارند؛ تنظیم `disabled` در این محیط‌ها رد می‌شود. در development/test/local حالت پیش‌فرض disabled است مگر `required` صریح شود.
- مسیرهای single upload، exact duplicate preflight، batch، ZIP archive extracted files و تولید DOCX/PDF قبل از Write Intent/Encrypted Persist اسکن می‌شوند.
- detection به HTTP 422، scanner unavailable/error به HTTP 503 تبدیل می‌شود. Audit append-only hash، نام sanitized و اندازه را ثبت می‌کند؛ bytes آلوده ذخیره نمی‌شوند. این logical block/quarantine attempt است، نه quarantine vault.
- Compose سرویس خصوصی `clamav` (tag feature line 1.5) را اضافه می‌کند؛ port 3310 به host publish نمی‌شود و signature DB در volume مستقل قرار دارد.
- تست ترکیبی 10 ماژول مرتبط: **131 passed، 3 skipped، 2 warnings**؛ `pytest --collect-only`: **478 tests**. Skipها به نبود arabic_reshaper مربوط‌اند؛ full suite یکپارچه اجرا نشده است.
- requirement/standards validators، compileall و YAML/JSON parse PASS شدند. fake ClamD پروتکل INSTREAM و API single/batch/archive/generator را پوشش می‌دهد؛ این‌ها جایگزین Engine واقعی ClamAV/EICAR رسمی یا Docker runtime نیستند.

## اولویت بعدی
1. اجرای ClamAV واقعی در Docker: database initialization/FreshClam، EICAR test signature، `OK/FOUND`، daemon-down و timeout؛ بررسی حافظه میزبان و private-network isolation.
2. اجرای گروه‌های test_document_generation، test_pdf_generation، کل document suite و سپس Full pytest در runner دارای PDF RTL dependencies و psycopg/PostgreSQL16؛ ثبت exit codeهای دقیق.
3. ایجاد شاخه مستقل Candidate167 و exact-head CI فقط پس از تکمیل package/replay/hash، بدون دست‌زدن به `main`.
4. تعیین تکلیف نیاز سازمان به quarantine vault جداگانه؛ Candidate167 payload آلوده را نگهداری نمی‌کند و فقط audit metadata/hash را ذخیره می‌کند.
5. ادامه Office corpus/UAT، PostgreSQL16/migration 048، Docker/browser/OCR/Windows Portable، independent pentest و load/soak برای بیش از 20 شرکت/500+ کاربر.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — Candidate166 — 2026-12-27

## Candidate166 — ادغام دو واریانت موازی Candidate165
- مبنای کار، سورس Candidate165-PDF-R2 است؛ کنترل OOXML Candidate165 از بسته Dropbox بازیابی و روی همان tree اعمال شد. دو snapshot قبلی Candidate165 حفظ شده‌اند و Candidate166 ادغام بایت‌به‌بایت یکی از آن‌ها نیست.
- آزمون ترکیبی ۹ ماژول: 118 passed، 3 skipped، 2 warnings؛ collect-only تعداد 465 را در 0.81 ثانیه شناسایی کرد. Full pytest یکپارچه timeout شد و PASS نیست.
- Requirement/standards validators، compileall، JSON/YAML parse و manifest verify برابر 278 فایل PASS.
- گام بعد: exact-head CI، PostgreSQL/Docker، PDF RTL واقعی، Browser E2E، OCR و Windows Portable. ClamAV/quarantine، corpus واقعی Office، UAT حقوقی، SSO/MFA، امنیت مستقل، backup/restore/DR و load/soak باز هستند.

## اولویت بعدی
1. آزمون هدفمند `tests/test_documents.py`, `tests/test_document_generation.py`, `tests/test_pdf_generation.py` و بررسی اثرات جانبی در مسیر single/batch/archive.
2. اجرای collect-only و دسته‌بندی اجرای کامل suite در runner با timeout مناسب؛ Full pytest را فقط پس از پایان کامل PASS اعلام کنید.
3. ساخت branch مستقل Candidate166 و exact-head CI، پس از تثبیت source bundle و manifest؛ `main` untouched بماند.
4. فعال‌کردن PostgreSQL16، Docker Compose، browser E2E، PDF RTL واقعی، OCR فارسی، Windows Portable/installer و UAT واقعی Office.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — Candidate165 — 2026-12-27

## Candidate165 — کنترل اثرات پایدار خطای وابستگی PDF فارسی
- helper `_import_module` در renderer، واردسازی `arabic-reshaper` و `bidi.algorithm` را جدا می‌کند و `PdfTextShapingDependencyError.distribution` دقیقاً مشخص می‌کند کدام بسته مفقود است؛ پاسخ 503 این نام را منعکس می‌کند.
- regression test تولید PDF به دو حالت مستقل تقسیم شد: `arabic_reshaper` غایب و `bidi/python-bidi` غایب در حالی‌که reshape در شاخه تستی stub می‌شود.
- پیش و پس از پاسخ 503، تعداد write-intentهای قرارداد و رخدادهای `contract.document_generated` سنجیده می‌شود؛ سند یا هدر intent نباید ایجاد شود.
- آزمون هدفمند: 2 passed؛ اجرای `test_document_generation.py + test_pdf_generation.py`: 19 passed، 3 skipped. آزمون 50 موردی doc-generation + documents دست‌کم 40 تست را گذراند و در مهلت 100 ثانیه هنگام تست گردش آرشیو طولانی timeout شد؛ Full گروهی تأیید نیست. schema/migration تغییر نکرد.
- Full pytest یکپارچه همچنان NOT VERIFIED است. اجرای 450-item collect موفق بود، اما دو تلاش سراسری در نقاط مختلف timeout شدند؛ گروه 30 تست اول در یک اجرای مستقل 30/30 پاس شد. این شواهد جایگزین full-suite pass نیست.
- Candidate165 local-only است؛ branch/PR/exact-head CI ندارد و `main` untouched است. PDF واقعی فارسی، PostgreSQL/Docker، Browser E2E، OCR فارسی، Windows Portable و UAT باز هستند.

## اولویت بعدی
1. اجرای `tests/test_document_generation.py` و تمام گروه‌های مرتبط روی یک محیط با dependencyهای کامل؛ سپس full pytest روی runner دارای زمان/منابع کافی و ثبت exact exit code.
2. نصب/در دسترس‌کردن `arabic-reshaper` و `python-bidi` از package mirror مجاز و بررسی PDF فارسی با استخراج متن، bidi و نمایش فونت؛ صرفاً 503 readiness کافی نیست.
3. اجرای PostgreSQL16 با migration 048 و بررسی checksum پایگاه‌های موجود، Docker runtime، Browser E2E، OCR و Windows Portable روی یک exact HEAD.
4. فقط پس از تطبیق کامل سورس و artifact، ایجاد branch/PR و CI Candidate جدید؛ `main` دست‌نخورده بماند.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — Candidate164 — 2026-12-27

## Candidate164 — گزارش کنترل‌شده وابستگی‌های تولید PDF فارسی
- نبود `arabic-reshaper` و `python-bidi` در محیط اجرایی محلی باعث می‌شد مسیر تولید PDF فارسی HTTP 500 مبهم برگرداند، با اینکه این دو بسته وابستگی الزامی پروژه‌اند.
- استثنای دقیق `PdfTextShapingDependencyError` تعریف شد؛ endpoint تولید PDF اکنون برای این کمبود HTTP 503 و پیام نصب دو بسته را می‌دهد و قبل از ایجاد سند/write intent متوقف می‌شود.
- تست regression خطای import را شبیه‌سازی می‌کند و 503، متن قابل‌اقدام و عدم ثبت سند را می‌سنجد. آزمون جدید missing-dependency: 1 passed؛ آزمون‌های DOCX و مسیرهای غیر PDF: 17 passed.
- دو آزمون تولید PDF واقعی در محیط فعلی fail شدند چون کتابخانه‌های mandatory نصب نیستند؛ این شکست‌ها به‌عنوان محیط ناقص ثبت شدند، نه skip/pass. wheel cache/package network موجود نبود.
- اجرای verbose کل suite با 449 تست collect‌شده آغاز شد اما در پنجره موجود تکمیل نشد. گروه‌های دیگر به‌صورت batch و مستقل اجرا شدند؛ شمارش batchها را نباید به‌عنوان Full pytest تفسیر کرد.
- هیچ migration یا schemaای تغییر نکرد. Candidate164 local-only است؛ GitHub branch/PR/exact-head CI ندارد و `main` untouched است. ZIP فقط پس از ایجاد/تأیید می‌تواند به Dropbox منتقل‌شده تلقی شود.

## اولویت ادامه
1. در runner دارای package mirror، نصب `pip install -e '.[dev]'` یا `arabic-reshaper` و `python-bidi` و اجرای واقعی PDF فارسی؛ بررسی استخراج متن/RTL و خروجی PDF.
2. اجرای باقی گروه‌های pytest و ثبت یک Full pytest با خروجی exit code صفر؛ full run فعلی تأیید نشده است.
3. اجرای PostgreSQL 16 exact-head CI با migration 048، سپس Docker runtime، Browser E2E، OCR smoke و Windows Portable/installer.
4. ادامه security/UAT، backup/restore/DR، SSO/MFA، TLS/KMS، malware quarantine و load/soak برای بیش از 20 شرکت/500+ کاربر.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---


## Candidate163 — جلوگیری از توقف کل pytest در محیط فاقد درایور PostgreSQL
- ده ماژول تست اختصاصی PostgreSQL به جای import مستقیم `psycopg` از `pytest.importorskip("psycopg")` استفاده می‌کنند؛ submoduleهایی مانند `psycopg.rows` فقط پس از عبور از guard import می‌شوند.
- هدف این است که محیط SQLite-only بدون درایور بتواند کل suite را جمع‌آوری کند؛ در PostgreSQL CI که درایور نصب است، تست‌ها حذف نمی‌شوند و همچنان اجرا خواهند شد.
- تست AST جدید `tests/test_pg_collection_policy.py` ترتیب import و guard را کنترل می‌کند و بازگشت import مستقیمِ بدون guard را رد می‌کند.
- قبل از اصلاح، `pytest` در collection با 10 خطای `ModuleNotFoundError: psycopg` متوقف می‌شد. پس از اصلاح، اجرای اولیه full pytest پس از guard از مرحله collection گذشت (448 مورد و 11 skip در آن اجرا) ولی timeout شد؛ پس از افزودن تست AST policy، اجرای نهایی `pytest --collect-only -vv` با exit code صفر، 449 تست را در 1.81 ثانیه جمع‌آوری کرد.
- گروه هدفمند `test_pg_collection_policy + test_test_suite_integrity + test_documents + test_migration_runner_policy + test_requirement_traceability + test_standards_register + test_release_manifest`: **66 passed**. هشدار ZIP duplicate-name از تست منفی کنترل‌شده حفظ شده است.
- full pytest اجرا شد اما در مهلت محیط تکمیل نشد؛ اجرای verbose روی سناریوی تجاری زمان‌بر متوقف و timeout شد. این run به‌هیچ‌وجه full-suite PASS شمرده نمی‌شود. `psycopg` در محیط نصب نشد چون دسترسی package network وجود نداشت؛ PostgreSQL/Docker محلی نیز حاضر نیستند.
- Candidate163 local-only است؛ GitHub branch/PR/exact-head CI ندارد و `main` untouched است. GO-LIVE همچنان NO-GO.

## اولویت ادامه
1. اجرای full pytest در runner دارای dependency کامل یا افزایش time budget و ریشه‌یابی سناریوهای طولانی تجاری؛ ثبت زمان و نتیجه هر job.
2. اجرای PostgreSQL16 روی exact head و اطمینان از اینکه ده ماژول درایور-دار به‌جای skip واقعاً اجرا می‌شوند.
3. اجرای Browser E2E، OCR engine smoke، Windows Portable/installer و Docker Compose روی همان head.
4. تکمیل بازبینی مستقل migration 048 و checksum پایگاه‌های موجود، UAT حقوقی فارسی، malware scanning/quarantine، backup/restore/DR، SSO/MFA، TLS/KMS، observability و load/soak برای بیش از 20 شرکت/500+ کاربر.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — Candidate162 — 2026-12-27

## Candidate162 — بازیابی آزمون‌های shadow‌شده
- ممیزی AST چهار تعریف آزمونِ قبلاً غیرقابل‌جمع‌آوری را در `tests/test_documents.py` و `tests/test_postgres_integration.py` پیدا کرد؛ علت، نام تکراری در سطح ماژول بود که تعریف قدیمی‌تر را هنگام import بازنویسی می‌کرد.
- نام هر چهار آزمون یکتا شد و یک تست AST دائمی برای جلوگیری از تکرار نام تست‌ها در ماژول‌ها و کلاس‌ها اضافه شد.
- اجرای یکی از سناریوهای بازیابی‌شده، فرض نادرست درباره ترتیب خروجی فهرست سند را آشکار کرد؛ assertion به مقایسه مجموعه شناسه‌ها تغییر یافت.
- نتایج محلی: 39 passed در `test_test_suite_integrity + test_documents + test_migration_runner_policy`. رجیستر نیازمندی، رجیستر استانداردها، compileall و parse فایل‌های JSON/YAML موفق شدند.
- فایل PostgreSQL integration syntax-check شد؛ ولی `psycopg` و PostgreSQL محلی در دسترس نیستند، بنابراین آزمون PostgreSQL Candidate162 اجرا نشده است.
- Candidate162 هنوز local-only است؛ هیچ branch/PR/exact-head CI ایجاد نشده و `main` تغییر نکرده است.

## اولویت ادامه
1. اجرای exact-head Linux/SQLite و PostgreSQL16 CI روی Candidate162؛ بررسی اینکه چهار آزمون بازیابی‌شده در collection و job واقعی حضور دارند.
2. اجرای Browser E2E، OCR engine smoke و Windows Portable/installer روی همان HEAD؛ ثبت artifact و SHA-256.
3. ادامه ممیزی امنیت Candidate161 migration 048 و بررسی checksum هر DB پیش از upgrade؛ هیچ migration اعمال‌شده تغییر نکند.
4. تکمیل malware scanning/quarantine، backup/restore/DR، SSO/MFA، TLS/KMS، observability، UAT حقوقی فارسی و load/soak برای بیش از 20 شرکت/500+ کاربر.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — Candidate161 — 2026-12-27

## Candidate161 — اتصال هویت بازبین امضای قرارداد به نشست PostgreSQL
- migration افزایشی `048_contract_signature_review_identity_guard.sql` trigger بازبینی امضا را به user/company/email امضاشده نشست متصل می‌کند.
- فقط `manager` و `senior_manager` در شرکت جاری می‌توانند review ثبت کنند؛ `reviewed_by` از ایمیل canonical حساب فعال گرفته و normalize می‌شود.
- تابع `SECURITY INVOKER` می‌ماند تا policy RLS عضویت فقط ردیف‌های خود کاربر را در اختیارش بگذارد. کنترل نسخه جاری/تأییدشده، active بودن قرارداد، استقلال از ثبت‌کننده و lock قرارداد حفظ شده‌اند.
- تست PostgreSQL برای direct-SQL forged reviewer، specialist role denial و canonical email ثبت شده؛ catalog و CI migration preflight به 048 به‌روزرسانی شدند.
- کاتالوگ محلی 48 migration دارد؛ Docker، psycopg/PostgreSQL runtime در این محیط حاضر نیست. PostgreSQL16 و exact-head CI هنوز NOT RUN هستند.
- نکته منشأ: Paper revision28 برای Candidate159 به migration048 اشاره داشت، اما binary و SQL دقیق آن در سورس بازیابی‌شده موجود نبود. Candidate161 implementation forward-only جدید است، نه ادعای بازیابی byte-for-byte آن Candidate. checksum باید پیش از هر upgrade واقعی با هر DB موجود تطبیق داده شود؛ mismatch باید fail-closed بماند.

## گام بعدی
1. اجرای آزمون‌های محلی catalog، migration traceability، contracts/signatures، و تست‌های مرتبط؛ بازسازی Manifest و ZIP پس از موفقیت.
2. اجرای PostgreSQL16 CI روی exact HEAD و مشاهده direct-SQL rejection/canonicalization واقعی؛ اگر checksum migration048 در هر DB از قبل وجود دارد، قبل از upgrade DBA آن را تطبیق دهد.
3. reconcile کردن Candidate159 rev2 و migration048 گمشده با artifact/backup رسمی در صورت بازیابی؛ تا آن زمان Candidate161 از لحاظ provenance مستقل باقی می‌ماند.
4. انتقال کامل Candidate161 به branch مستقل GitHub، PR Draft و CI دقیق؛ main دست‌نخورده بماند.
5. پس از CI، Docker runtime/OCR، Browser E2E و Windows Portable/installer روی همان HEAD؛ سپس UAT حقوقی فارسی و گیت‌های امنیتی/عملیاتی.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — Candidate160 — 2026-12-27

## Candidate160 — پیش‌بررسی میزبان فایل Secret OCR
- ابزار `scripts/validate_ocr_worker_secret.py` قبل از اجرای Docker Compose مسیر absolute، نبود symlink در مسیر، parent امن، regular file، UID:GID `10001:10001`، mode `0400`، اندازه 1..4096، UTF-8 و نبود whitespace/control character را بررسی می‌کند.
- فایل با `O_NOFOLLOW` و `O_NONBLOCK` باز می‌شود؛ `fstat` قبل/بعد از خواندن برای کشف تغییر فایل مقایسه می‌شود. هیچ token در stdout/stderr/JSON افشا نمی‌شود.
- Linux CI و README به پیش‌بررسی جدید متصل شدند.
- آزمون مستقل Candidate160 و آزمون‌های CLI/Compose: **53 passed**؛ OCR/استخراج: **17 passed**؛ امضا: **9 passed**؛ بازرگانی: **26 passed**؛ جمع گروه‌های مستقل با پایان تمیز **105 passed**. Full pytest نیست.
- یک ثبت Candidate159 rev2 در Paper revision 28 وجود دارد که به migration 048 و hash بسته rev2 اشاره می‌کند؛ فایل باینری و سورس migration 048 در Dropbox/Library/container فعال این نوبت پیدا نشد. Candidate160 بر پایه snapshot Candidate158 ساخته شده و ادعای شامل‌شدن آن تغییرات ناشناخته را ندارد.

## گام بعدی
1. بازیابی و تطبیق باینری Candidate159 rev2 و migration 048 مرجع، پیش از هر ادغام یا ادعای نسخه canonical.
2. اجرای Docker Compose و preflight در Linux runner روی exact HEAD و مشاهده مجوز واقعی secret در کانتینر.
3. انتقال تمام فایل‌های تغییرکرده Candidate160 به شاخه GitHub فقط پس از تطبیق byte/hash کامل؛ از PR ناقص یا placeholder خودداری شود.
4. اجرای PostgreSQL16 و authenticated browser E2E، سپس Windows Portable/installer دقیقاً روی همان HEAD.
5. ادامه UAT حقوقی فارسی، malware scanning/quarantine، backup/restore/DR و آزمون بار بیش از 20 شرکت/500 کاربر.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — Candidate159 — 2026-12-27

## Candidate159 — پیش‌بررسی میزبان فایل Secret OCR
- ابزار جدید `scripts/validate_ocr_worker_secret.py` قبل از اجرای Docker Compose مسیر absolute، نبود symlink در مسیر، parent امن، regular file، UID:GID `10001:10001`، mode `0400`، اندازه 1..4096، UTF-8 و نبود whitespace/control character را بررسی می‌کند.
- فایل با `O_NOFOLLOW` و `O_NONBLOCK` باز می‌شود؛ `fstat` قبل/بعد از خواندن برای کشف تغییر فایل مقایسه می‌شود. هیچ token در stdout/stderr/JSON افشا نمی‌شود.
- Linux CI و README به پیش‌بررسی جدید متصل شدند.
- آزمون مستقل Candidate159: **14 passed**؛ آزمون‌های موجود Candidate158 برای CLI/Compose: **39 passed**. فرمان ترکیبی وسیع‌تر timeout شد و Full pytest نیست.
- ابزار Candidate159 local-only است؛ Docker runtime، PostgreSQL16، browser E2E، OCR واقعی، Windows Portable و exact-head CI هنوز تأیید نشده‌اند.

## گام بعدی
1. اجرای مستقل آزمون‌های OCR/Worker، قرارداد/امضا، گردش‌کار و بازرگانی روی بسته Candidate159 و ثبت نتایج هر گروه جداگانه.
2. اجرای Docker Compose و preflight در Linux runner روی exact HEAD و مشاهده مجوز واقعی secret در کانتینر.
3. انتقال تمام فایل‌های تغییرکرده Candidate157–159 به شاخه GitHub فقط پس از تطبیق byte/hash کامل؛ از PR ناقص یا placeholder خودداری شود.
4. اجرای PostgreSQL16 و authenticated browser E2E، سپس Windows Portable/installer دقیقاً روی همان HEAD.
5. ادامه UAT حقوقی فارسی، malware scanning/quarantine، backup/restore/DR و آزمون بار بیش از 20 شرکت/500 کاربر.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — Candidate158 — 2026-12-27

## Candidate158 — کنترل secret فایل‌محور Compose
- محدودیت رسمی Docker Compose: وقتی secret از `file` می‌آید، bind mount می‌شود و `uid/gid/mode` در long syntax اعمال نمی‌شوند؛ فایل میزبان باید مالک UID:GID `10001:10001` و mode `0400` داشته باشد. به همین دلیل فیلدهای غیرمؤثر از Compose حذف و preflight واقعی `stat` به CI افزوده شد.
- CLI فایل secret را non-blocking باز می‌کند؛ FIFO، فایل غیر regular، symlink و مالکیت UID نامنطبق را رد می‌کند. فایل فقط در startup خوانده می‌شود.
- چرخش عملیاتی مستند شد: نشست جدید، فایل جدید secure، به‌روزرسانی مسیر، stop/recreate سرویس، اعتبارسنجی و سپس revoke/remove نشست قدیمی.
- نتایج محلی: CLI/Compose tests **39 passed**؛ OCR/worker/extraction **17 passed**؛ مجموع چهار ماژول مشخص **56 passed**. فرمان گسترده‌تر contract/signature/commercial/workflow timeout شد و PASS ثبت نمی‌شود.
- Docker و psycopg در محیط فعلی حاضر نیستند؛ full pytest و Docker runtime / PostgreSQL16 / browser / Windows exact-head تأیید نشده‌اند.
- Candidate158 هنوز local-only است؛ هیچ branch/PR/CI روی آن ساخته نشده؛ `main` untouched و آخرین CI معتبر Candidate149 PR #168 / run #1749 است.

## اولویت بعدی
1. اجرای Docker Compose runtime واقعی در runner/محیط Linux روی همین سورس و بررسی `stat` secret داخل container، سپس CI دقیق Candidate158.
2. ساخت نشست آزمایشی محدود و سنجش رفتار expiry/revoke در میانه job، بدون ثبت failure یا audit توسط worker فاقد مجوز.
3. بازبینی مستقل security و migration 044/045/046 ordering؛ هیچ migration اعمال‌شده تغییر نکند.
4. UAT فارسی/حقوقی OCR، malware scanning/quarantine و secret lifecycle عملیاتی.
5. پس از کامل‌شدن تست‌های هم‌HEAD، ساخت Windows Portable/installer و مستندات نصب.

`GO-LIVE = NO-GO`; `overall_progress_percentage = NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

---

# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — 2026-12-27

## Candidate157 — بازیابی سورس و سخت‌سازی Worker OCR
- Candidate149 source bundle از artifact رسمی CI #1749 دریافت شد؛ مبنا HEAD `bb10a6aa69298372573e50f620134c2e968045c9` و artifact ID `17928619792` بود. بسته Candidate156 در Dropbox پیدا نشد؛ بنابراین Candidate157 به‌عنوان شاخه محلی مبتنی بر Candidate149 ساخته شده و ادعای اعمال خودکار patchهای Candidate150–156 ندارد.
- اصلاحات: تفکیک 401/403/409 به auth_lost/access_denied/stale، کد خروج‌های 3/5/4، مکث و retry در polling پس از stale، secret فایل‌محور با mode=0400، runtime validator برای `/proc` و cgroup v2 با probe واقعی نوشتن در `/tmp`، Dockerfile/Compose profile سخت‌شده، و گیت runtime در Linux CI.
- نتایج محلی جداگانه: OCR/worker/extraction/Compose/سه گیت بایگانی 57 passed؛ commercial 26 passed؛ workflow 29 passed؛ dashboard/async forms 34 passed؛ مجموع این چهار گروه 146 passed. `compileall`, requirement traceability، standards register و YAML parsing موفق.
- محیط فعلی Docker CLI ندارد و `psycopg` نصب نیست؛ runtime validator روی محیط توسعه با شکست مورد انتظار اجرا شد، نه داخل Docker. پس Docker build/runtime و Full pytest این candidate اثبات نشده‌اند.
- Candidate157 هنوز local-only است؛ branch/PR/exact-head CI ندارد. `main` تغییر نکرده است؛ آخرین مرجع CI تأییدشده Candidate149 PR #168 / run #1749 است.

## اولویت‌های بعدی توسعه
1. تکمیل و بازبینی منبع Candidate157، تولید manifest/ZIP source-only و patch، سپس انتقال کامل همه تغییرها به branch جدید مبتنی بر HEAD معتبر Candidate149؛ branch یا PR ناقص ایجاد نشود.
2. اجرای exact-head CI پنج‌گانه شامل Docker OCR runtime، PostgreSQL 16، browser E2E، OCR engine smoke و Windows؛ رفع هر شکست و تکرار CI روی همان HEAD نهایی.
3. reconcile کردن Candidate150–156 که قبلاً local-only مستند شده‌اند با Candidate157؛ فقط با hash و diff واقعی، نه صرفاً از روی خلاصه checkpoint.
4. تکمیل runbook چرخش نشست OCR، supervisor restart و رفتار graceful در صورت expiry در میانه job؛ session نامعتبر نباید lease یا نتیجه را ثبت کند.
5. بازبینی مستقل کد روی tenant/session binding، مجوزهای OCR، ACL تابع SECURITY DEFINER و سازگاری migration با پایگاه‌های موجود؛ migration اعمال‌شده تغییر نکند و migration 044 در DBهایی که 045 را دارند backfill نشود.
6. تکمیل UAT دستی فارسی/حقوقی و سنجش کیفیت OCR، سقف ورودی PDF/تصویر، اصلاح انسانی و provenance؛ سپس FTS tenant-scoped و نسخه‌بندی normalization فارسی/عربی را جداگانه طراحی کنید.
7. تکمیل malware scanning/quarantine قبل از OCR و بهره‌برداری آرشیو؛ تکمیل SSO/MFA، TLS/KMS/secret lifecycle، SBOM/provenance/signing، WORM/off-host audit، backup/restore/DR، monitoring/runbook، accessibility و load/soak برای بیش از 20 شرکت و 500+ کاربر.

## مرز انتشار و درصد
`GO-LIVE = NO-GO`. Portable ویندوز Candidate149 فقط SQLite/loopback و تک‌دستگاهی است؛ OCR engine/worker جداگانه provision می‌شود و در EXE نیست. CI Candidate149 جایگزین UAT حقوقی فارسی یا گواهی Candidate157 نیست. `overall_progress_percentage = NOT CERTIFIED`؛ تا تصویب WBS وزن‌دار و baseline قابل‌اندازه‌گیری عدد کلی اعلام نشود.

---

# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — 2026-12-26

## وضعیت فعلی شاخه‌ها و PRها
- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Candidate148 branch: `feature/candidate-148-ocr-worker-identity-2026-12-25`، آخرین head مستندات `b6b10de08ac6e8fe0bc126b9a20fe1a654af6eb9`، PR #167 Draft/Open/Unmerged.
- Candidate149 branch: `feature/candidate-149-revocable-ocr-worker-session-2026-12-26`، PR #168 Draft/Open/Unmerged، base آن Candidate148 با SHA بالا است.
- کد/آزمون Candidate149: commit `aeecbe14b842c08b56429ff97d6308782aa14789`.
- آخرین ثبت شواهد Candidate149: commit `70fa5e27c217ee9bf54565be44af43eb50e5b0b5`. تغییرات اخیر مستنداتی‌اند؛ هیچ merge یا تغییر در `main` انجام نشده است.

## Candidate149 — تغییر اجرایی
- CLI از `HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN` برای ورود Bearer استفاده می‌کند؛ `HOLDING_SMART_DOCUMENT_WORKER_USER_ID` به‌تنهایی credential نیست.
- `canonical_document_ocr_worker_actor` hash نشست را در هر عملیات از پایگاه داده بازاعتبارسنجی می‌کند: active، منقضی‌نشده، لغونشده، حساب فعال و user ID منطبق.
- PostgreSQL از تابع محدود `holding_private.resolve_active_session` استفاده می‌کند؛ SQLite نیز session/user را مستقیماً بررسی می‌کند.
- اعتبارسنجی در claim، تمدید lease، خواندن سند منبع پین‌شده، completion و failure اعمال می‌شود.
- نقش در شرکت باید دقیقاً `{document_ocr_worker}` باشد؛ ایمیل ممیزی فقط از DB خوانده می‌شود. هیچ migration جدیدی در Candidate149 اضافه نشده است.
- نشست ۱۲ ساعت عمر دارد؛ refresh خودکار پیاده نشده است. secret manager، چرخش امن token و restart کنترل‌شده supervisor باید قبل از production عملیاتی شوند.

## شواهد آزمون و تحویل
- [CI #1740](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51992173343) روی کد/تست Candidate149: پنج job از پنج job SUCCESS.
- [CI #1746](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51993187299) روی head `b38d3cef63d3f7578db6e6fc8b7b1105d4df786b` و README اصلاح‌شده Portable: پنج job از پنج job SUCCESS.
- Linux و Windows هرکدام: 388 passed، 65 skipped، 2 warnings. skippedها pass نیستند؛ warning غیرمسدودکننده PyInstaller درباره hidden import اختیاری `psycopg_binary._uuid` باقی است.
- PostgreSQL 16 integration، authenticated Chromium E2E، Tesseract/Poppler OCR smoke برای تصویر/PDF با زبان‌های فارسی/انگلیسی، Docker build و PostgreSQL Compose smoke موفق.
- Windows launcher هنگام اشغال پورت 8000، پورت آزاد 64487 انتخاب کرد؛ EXE خارج از checkout و guided installer smoke موفق؛ 1513/1513 checksum فایل‌های Portable معتبر.
- آزمون هدفمند محلی OCR: 17 passed، 2 skipped؛ compileall موفق. Full pytest محلی به دلیل نبود psycopg هنگام collection قابل تأیید نبود؛ CI PostgreSQL مرجع آزمون یکپارچه است.
- artifactهای دقیق run #1746 در docs/CANDIDATE_149_OCR_WORKER_REVOCABLE_SESSION_2026-12-26.md با ID و SHA ثبت شده‌اند. Artifactهای GitHub در 2027-01-25 منقضی می‌شوند؛ نسخه پایدار در پوشه 05_Final_Handover Dropbox باید نگهداری شود.

## اولویت‌های بعدی توسعه
1. همگام‌سازی دفتر ردیابی نیازمندی‌ها با Candidate149 و شواهد exact CI؛ اعتبارسنج JSON و تعداد مسیرهای source/test در CI حفظ شود.
2. تکمیل runbook چرخش نشست OCR، supervisor restart و رفتار graceful در صورت expiry در میانه job؛ session نامعتبر نباید lease یا نتیجه را ثبت کند.
3. بازبینی مستقل کد روی tenant/session binding، مجوزهای OCR، ACL تابع SECURITY DEFINER و سازگاری migration با پایگاه‌های موجود؛ migration اعمال‌شده تغییر نکند و migration 044 در DBهایی که 045 را دارند backfill نشود.
4. تکمیل UAT دستی فارسی/حقوقی و سنجش کیفیت OCR، سقف ورودی PDF/تصویر، اصلاح انسانی و provenance؛ سپس FTS tenant-scoped و نسخه‌بندی normalization فارسی/عربی را جداگانه طراحی کنید.
5. تکمیل import migration عمومی‌تر از CSV تأمین‌کننده: mapping نسخه‌دار، preview/no-write، row-level rejection، duplicate approval، reconciliation و rollback؛ XLSX و واردسازی قرارداد بدون source mapping معتبر، حدس یا merge خودکار پیاده نشود.
6. تکمیل malware scanning/quarantine قبل از OCR و بهره‌برداری آرشیو؛ تکمیل SSO/MFA، TLS/KMS/secret lifecycle، SBOM/provenance/signing، WORM/off-host audit، backup/restore/DR، monitoring/runbook، accessibility و load/soak برای بیش از 20 شرکت و 500+ کاربر.

## مرز انتشار و درصد
`GO-LIVE = NO-GO`. Portable ویندوز فقط SQLite/loopback و تک‌دستگاهی است؛ OCR engine/worker جداگانه provision می‌شود و در EXE نیست. CI موفق جایگزین UAT حقوقی فارسی، بازبینی امنیت مستقل، آزمون بار سازمانی یا امضای مالک نیست. `overall_progress_percentage = NOT CERTIFIED`؛ تا تصویب WBS وزن‌دار و baseline قابل‌اندازه‌گیری عدد کلی اعلام نشود.


## Candidate168 — گام بعدی و گیت‌های باز

1. اجرای docker compose up -d clamav holding-smart و بررسی کامل شدن signature database در logها.
2. اجرای docker compose exec holding-smart python -m scripts.smoke_clamav_live و ثبت خروجی واقعی clean/EICAR با نسخه image و زمان signature update.
3. اجرای full pytest، PostgreSQL 16 integration، Browser E2E، Windows Portable/installer و UAT حقوقی/بازرگانی روی exact head.
4. تعیین تکلیف quarantine vault مستقل؛ Candidate167/168 فایل آلوده را discard می‌کنند و vault نگهداری ندارند.
5. حفظ وضعیت GO-LIVE = NO-GO تا بسته شدن گیت‌های runtime، امنیت، پشتیبان‌گیری، UAT و پذیرش سازمانی.


## Candidate171 — PostgreSQL connection pool / مدیریت ظرفیت اتصال — 2027-01-01

- Candidate170 آزمون PostgreSQL واقعی تا 50 کاربر مستقل، 100 write هم‌زمان و 100 رد دسترسی cross-tenant را با موفقیت گذراند (CI #1860، پنج job از پنج job).
- ممیزی کد نشان داد مسیر API برای هر درخواست psycopg.connect جدید ایجاد می‌کرد؛ این الگو برای رشد هم‌زمانی کارآمد و قابل‌کنترل نبود.
- Candidate171 یک psycopg_pool مشترک process-local، سقف اتصال 30، صف محدود 500، timeout انتظار 20 ثانیه و خطای HTTP 503 مشخص برای pool exhaustion اضافه می‌کند. این مقادیر برای هر worker process هستند؛ مجموع اتصال‌ها برابر تعداد worker ضربدر max_size است.
- مسیر explicit URL در provisioning/management عمداً اتصال مستقل باقی می‌ماند. API credentials از pool استفاده می‌کنند.
- تست‌ها: اعتبارسنجی حدود pool، بازگرداندن/rollback اتصال pooled و PostgreSQL integration برای reuse و سقف اتصال.
- گام بعدی: exact-head CI روی Candidate171؛ سپس concurrency smoke در 50 و 100 کاربر، ثبت P50/P95/P99 و بررسی PostgreSQL max_connections. آزمون 500+ کاربر و soak در staging واقعی هنوز لازم است.
- PR پایه Candidate170 (#171) ادغام نشده است؛ Candidate171 باید به‌صورت stacked PR و بدون تغییر main ادامه یابد.
- GO-LIVE = NO-GO؛ overall progress = NOT CERTIFIED تا baseline وزن‌دار و UAT/امنیت/DR/load/owner approvals.



## Candidate171 — Exact-head completion and remaining organizational gates

- Exact tested application HEAD: `58c9ae8ca8c5264150915852b3f959f869ce6321`; CI #1868 / run 53045871377 completed SUCCESS (5/5).
- PostgreSQL 16 pool reuse/bounds, 100-user concurrency, 200 successful writes and 200 cross-tenant denials passed.
- Full pytest, Docker/Compose, ClamAV, OCR worker, browser E2E, Windows Portable and installer smoke passed.
- Artifacts are available in GitHub Actions run #1868; source and Portable ZIPs have been downloaded and CRC/checksums verified. They have not been uploaded to Dropbox as binary files; the Paper checkpoint and run details are saved in Dropbox.
- Next technical scale gate: staging-based 250/500+ users and multi-hour soak with production-like traffic, pool wait/timeout, P95/P99, PostgreSQL connection headroom, CPU/RAM, error rate and restart/recovery. The 100-user test does not certify 500+ capacity.
- Still open before go-live: independent security review/pentest, SSO/MFA, TLS/KMS/secret lifecycle, SBOM/provenance/signing, backup/restore/DR, quarantine retention decision, Persian legal/commercial UAT, accessibility verification and owner sign-off.
- `GO-LIVE = NO-GO`; overall project percent remains `NOT CERTIFIED` until the weighted WBS is approved.


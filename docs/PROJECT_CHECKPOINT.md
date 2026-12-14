# Checkpoint — 2026-12-13 (Candidate 087 CI verified)

- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Candidate 087 code commit: `6431d78ecb9f68f507b1c0d6800f70cae9137c98`; GitHub Actions run `49129880441` completed SUCCESS in all three jobs.
- Verified gap: purchase receipt and supplier return API endpoints supported Idempotency-Key but the dashboard forms did not send one.
- Implemented: SHA-256 payload-fingerprinted per-company/order keys (receipt scope additionally includes receipt ID); sessionStorage-safe replay; clear the active key only for HTTP 409; keep it through network/timeout/5xx uncertainty; disable the relevant submit button during the write.
- No database schema or server-side amount, quantity, quality, stock, warehouse locking, company authorization or audit behavior was changed.
- CI: Linux 221 passed / 37 skipped / 1 warning; Windows SQLite 221 passed / 37 skipped / 1 warning; PostgreSQL 16 integration SUCCESS; Docker application and maintenance image builds SUCCESS; Windows launcher and standalone portable EXE smoke SUCCESS.
- Source Manifest: 158/158 SHA-256 entries verified with no missing files or mismatches. Windows Portable Manifest: 1,510/1,510 entries verified with no missing files or mismatches. Both ZIP archives passed integrity tests.
- Source ZIP SHA-256: `0dce2d07ffeffd6895f82fd8ea9371fb34a8283c3b8f6d9914ec4a6754d06a89`.
- Windows Portable ZIP SHA-256: `fa49cf7c2595073b9f6f2aa918c477ff2e7098cadc4635fd4c014a39b407506e`.
- PR #100 is OPEN / UNMERGED, based on Candidate 086. PR #99 (Candidate 086) and PR #98 (Candidate 085) are also OPEN / UNMERGED; merge order and independent review are required.
- Main branch was rechecked after CI and remains `a4c7fae2e170236595d1859374a579edee843a3e`; no Candidate 087 change was merged to `main`.
- Documentation checkpoint commit `2e06053f7f032442eddb9474f7ed5f99db2e72e4` passed GitHub Actions run `49130730019` in all three jobs. The release bundle SHA-256 is kept in the external `.sha256` file rather than embedded in this source checkpoint.
- Production GO-LIVE remains NO-GO pending independent security review, identity/SSO/MFA, PostgreSQL backup/restore/failover, 500+ user soak, UAT, monitoring and operational ownership.

---

- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Base: Candidate 086 CI-verified head `6a9b81dc9edb767442894ba3fa9678c509ab1bbf`; Candidate 086 code CI run `49128091256` succeeded (Linux 218 passed / Windows 218 passed; PostgreSQL 16, Docker, Windows launcher and portable EXE smoke all succeeded).
- Problem: the commercial API accepted Idempotency-Key for purchase receipt and supplier return writes, but their dashboard forms omitted it.
- Implemented: per-company/order (and receipt for returns) SHA-256-fingerprinted browser keys; sessionStorage-backed safe replay; 409-only scoped clear; disabled submit buttons during requests.
- Added tests: API replay/mismatch/state-change/row+audit uniqueness; Node helper behavior for stable key, scope isolation, fingerprint rotation, reload persistence and one-scope clearing; form assertions for both receipt and return paths.
- No database schema or server-side amount/inventory/quality gates changed. Commercial validation and server-side idempotency implementation are preserved.
- Candidate 087 CI status is pending after code commit. Release and checksums must be recorded only after CI artifacts are downloaded and verified.
- Candidate 086 PR #99 and Candidate 085 PR #98 remain open/unmerged. Do not merge to main without appropriate review and dependency order.
- Production GO-LIVE remains NO-GO pending independent security review, identity/SSO/MFA, PostgreSQL backup/restore/failover, 500+ user soak, UAT, monitoring and operational ownership.

---

# Checkpoint — 2026-12-13 (Candidate 086 CI verified)

- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Base: Candidate 085 head `d837bca1b225e42c2fd5e872225b1de8f04dd0de`; Candidate 085 code CI `49126696363` succeeded across Linux, Windows SQLite, PostgreSQL 16 and portable EXE smoke.
- Work item: recover contract submit/approval/archive idempotency keys after authoritative HTTP 409 without discarding keys after uncertain transport failures.
- Implemented: tracks active submit/approval/archive scope and clears only that scope on 409. Network/timeout/5xx keep the pending key for safe replay.
- Added: Node behavior coverage for scope isolation, stable reuse, fingerprint rotation, sessionStorage reload and scoped key reset; static assertions for all three workflow branches and the 409-only cleanup.
- Candidate 086 PR #99: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/99 (OPEN, UNMERGED, stacked on PR #98); code commit `d0f754f468a3fb3c75889fc733bc2affa090ff78` passed GitHub Actions run `49128091256` in all three jobs.
- CI results: Linux 218 passed / 37 skipped / 1 warning; Windows SQLite 218 passed / 37 skipped / 1 warning; PostgreSQL 16 integration SUCCESS; Docker application and PostgreSQL maintenance image builds SUCCESS; Windows launcher and standalone portable EXE smoke SUCCESS.
- Local tests: `tests/test_dashboard.py` and `tests/test_workflow.py`: 32 passed; JavaScript syntax check and Python compileall passed.
- Source Manifest: 157/157 entries verified. Windows Portable Manifest: 1,510/1,510 entries verified. No missing files or hash mismatches.
- Source ZIP SHA-256: `3d0d3481603664a3c869cc1d1eadd098171ed7a3c3f176437dd911595a9c43a6`.
- Windows Portable ZIP SHA-256: `02e50fe96732386f8120bd24c644eefcb72503a789f5855f601597a33f3e1be4`.
- Release bundle ZIP SHA-256: `459bc59c1511f16bb431b2e024efe36828a852d921d9e138baea0efae10290ce`.
- Candidate 085 remains open/unmerged as PR #98; Candidate 086 is stacked on that branch. Do not merge either candidate into `main` without independent review.
- Existing approval stages, current-version requirements, independent signature review and database archive triggers remain unchanged. Production GO-LIVE remains NO-GO pending security, identity, backup/DR, 500+ user soak, UAT, monitoring and operational gates.

---

# Checkpoint — 2026-12-13 (Candidate 085 CI verified)

- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Base: Candidate 084 branch head `c3c73e29db42111768816e0b3acedc691681a864`; Candidate 084 CI run `49125401643` succeeded in all three jobs (test, PostgreSQL 16 integration and Windows smoke).
- Work item: close the dashboard gap where contract document upload and DOCX/PDF generation endpoints accepted Idempotency-Key but the UI did not send it.
- Implemented: file SHA-256-bound upload keys; company/contract/operation-scoped DOCX/PDF keys; sessionStorage persistence; success-after-list-refresh clearing; HTTP 409 stale-key rotation; in-flight button protection.
- Added: Node behavior coverage for key reuse, reload persistence, changed-payload rotation and independent scope clearing; static assertions for all three document write endpoints.
- Candidate 085 PR #98: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/98 (OPEN, UNMERGED, stacked on PR #97); code commit `d04cd46de38c6b1dbc4626e4437146d384583ea4` was verified by CI run `49126696363`, completed SUCCESS in all three jobs.
- CI results: Linux 216 passed / 37 skipped / 1 warning; Windows SQLite 216 passed / 37 skipped / 1 warning; PostgreSQL 16 integration SUCCESS; Docker application and maintenance image builds SUCCESS; Windows launcher and standalone portable EXE smoke SUCCESS.
- Source Manifest: 156/156 entries verified, no mismatches/missing files. Windows portable Manifest: 1,510/1,510 entries verified, no mismatches/missing files.
- Deliverables: source ZIP SHA-256 `6cd1ce57520d5844dcfce142581b665d99825c19a57b8f6a01d5ca2d655c91f9`; Windows portable ZIP SHA-256 `285468d6dc9cb5ba6b1da2ff27a6a533717a6de41a8d1b7e14aa3df656f923ca`; release bundle ZIP SHA-256 `4c8f9211fd63f7f22872e6756a810261b3f5dd028f79387269089a60950d5309`.
- Latest observed `main` tip remains `a4c7fae2e170236595d1859374a579edee843a3e`; Candidate 085 and Candidate 084 remain open/unmerged.
- Candidate 084 remains open/unmerged as PR #97; Candidate 085 is stacked on its branch. Do not merge either candidate into `main` without review.
- Release gates remain: organizational PostgreSQL deployment, security review/penetration test, production identity and secret management, backup/restore/failover rehearsal, 500+ user soak, UAT, monitoring and operational ownership. GO-LIVE remains NO-GO.

---

# Checkpoint — 2026-12-13 (Candidate 084 CI verified)

- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Candidate 084 working base: Candidate 083 branch head `7d57426b873fa53b1d929fb000502111e2493900`; Candidate 083 doc-only CI run `49120636541` was verified successful across `test`, `postgres-integration` and `windows-smoke` jobs.
- Current change: stable idempotent timestamps for generated DOCX/PDF documents; immutable tenant-scoped generation reservation; deterministic DOCX ZIP member timestamps; PostgreSQL migration 040; regression tests and updated documentation.
- Local checks: Python compileall passed; **33 targeted document/write-intent tests passed**; 4 release-manifest tests passed; Node syntax checks and whitespace checks passed.
- Local full-suite limitations: PostgreSQL tests could not be collected because `psycopg` is absent, package installation could not reach the package index, and a non-PostgreSQL full-suite attempt exceeded the local command time limit. These local limitations were covered by successful GitHub Actions validation on commit `f593c1c023203dbe0b59045b237ceb0cc5515aba`.
- Candidate 084 PR #97: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/97 (OPEN, UNMERGED), stacked on Candidate 083 / PR #96. CI run `49124117453` completed SUCCESS across `test`, `postgres-integration` and `windows-smoke`: Linux 215 passed / 37 skipped / 1 warning; Windows SQLite 215 passed / 37 skipped / 1 warning; PostgreSQL 16 integration SUCCESS; Windows launcher and standalone portable EXE smoke SUCCESS (database, authenticated health, dashboard HTML and API routes verified). Source manifest: 155/155 files verified. Windows Portable manifest: 1,510/1,510 entries verified with no missing/mismatches. Source ZIP SHA-256 `073fe68a8477441c343fb8c310a567e8a44056a2b9bc449aff7a0bc6d12ece26`; Windows Portable ZIP SHA-256 `ee71316170f3c16533e250eece47aa72680cb58b2d25fa1cd169ff9b664c6d2d`.
- Latest observed `main` tip (2026-12-13): `a4c7fae2e170236595d1859374a579edee843a3e` (`feat(auth): add secure self-service password change`). PRs #94, #95, #96 and #97 remain open/unmerged (verified 2026-12-13); Candidate 084 has not been merged to `main`.
- Prior PRs #94, #95 and #96 remain open/unmerged (verified 2026-12-13); `main` was unchanged at the last remote inspection.
- Archive/approval/signature review gates remain unchanged. Production GO-LIVE remains NO-GO pending the gates in `docs/SECURITY_AND_RELEASE_GATES.md`.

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


## Current implementation checkpoint — 2026-12-13 (Candidate 082 — CI validated; PR #95 open/unmerged)

### Baseline
- Working baseline: CI #979 Candidate 081, commit `4c59b621ac62a981ce52b6c2bc7aa58cda22cff0`, PR #94 (open, not merged).
- The CI #979 source artifact was retrieved and its outer and inner ZIP SHA-256 values matched the recorded artifact hashes. The extracted source manifest verified 151/151 files before changes.
- PR #94 has no submitted independent review at this checkpoint; GO-LIVE remains NO-GO.

### Candidate 082 — RFQ close/cancel idempotency
- `POST /api/commercial/rfqs/{rfq_id}/close` and `/cancel` accept optional `Idempotency-Key` headers.
- Same-key/same-RFQ retry replays the original HTTP 200 response; same key with a different RFQ target in the same tenant returns HTTP 409.
- Key claim, state transition, audit event and stored response share the transaction. Authorization and RFQ existence checks precede replay.
- Dashboard persists a pending key per company/RFQ/action until a successful response, so a network retry reuses the same key.
- SQLite regression and PostgreSQL concurrent replay tests have been added. CI run `49116138631` on code commit `dbb1adb2deddb60169e2ad79024b5d47f7129fdd` completed SUCCESS: Linux 212 passed / 37 skipped / 1 warning; Windows 212 passed / 37 skipped / 1 warning; PostgreSQL 16 integration, Docker Compose runtime smoke, and Windows Portable smoke all passed. Source Manifest: 152 files; Windows SHA-256 Manifest: 1,510 entries with no missing/mismatched files. PR #95 remains open and unmerged, stacked on PR #94; main is unchanged.

### Release boundary
- Windows Portable remains a single-machine SQLite/localhost demonstration package. It is not the PostgreSQL deployment for 20+ companies / 500+ users.
- Organizational GO-LIVE remains NO-GO pending independent security review and penetration test, SSO/MFA, TLS and production secrets, PostgreSQL backup/restore and failover rehearsal, 500+ user soak test, UAT, monitoring, rollout controls and operational ownership.


## Current implementation checkpoint — 2026-12-13 (Candidate 083 — CI validated; PR #96 open/unmerged)

- Baseline is Candidate 082 CI-validated head `9054feb35d1ec3a5926f948ca795e93ef3a2e184`, PR #95 remains open and unmerged.
- Added optional `Idempotency-Key` to `POST /api/contracts/{contract_id}/signatures`.
- Fingerprint is bound to the tenant, contract, immutable document/version/hash, signer identity/capacity/authority reference, signing method and normalized UTC signing time.
- Idempotency reservation, immutable signature evidence row, audit event and HTTP 201 response are stored in the same transaction.
- Replay occurs only after authorization, contract ownership and immutable document association are verified; it precedes live lifecycle gates so a committed record can be replayed after archival or later version creation.
- New operations remain blocked unless the contract is active and the document belongs to the currently approved version. Independent review and archive readiness gates are unchanged.
- UI preserves a pending key per company/contract/document and clears it only after a successful response.
- Added SQLite replay/mismatch/post-archive tests and PostgreSQL concurrent-retry coverage. CI run `49119954416` completed SUCCESS on application code commit `3ef1b542daa312f2fb63cf8972347bd5812aa9a8`: Linux 212 passed / 37 skipped / 1 warning; Windows 212 passed / 37 skipped / 1 warning; PostgreSQL 16 integration, Docker Compose runtime smoke and Windows Portable smoke all passed. Source Manifest and extracted source archive: 153/153. Windows Portable SHA-256 manifest: 1,510/1,510. PR #96 remains open and unmerged, stacked on PR #95; main is unchanged.
- GO-LIVE remains NO-GO pending independent review, security, recovery, load, UAT and operational release gates.


## Checkpoint — 2026-12-14 (Candidate 088 CI verified)

- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Candidate: PR #101 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/101.
- Candidate branch: `feature/holding-smart-c088-purchase-order-issue-ui-idempotency-2026-12-14`.
- Exact validated head: `78b2b458794b7a5ea2319ab5895c33486ed066c8`.
- Parent dependency: Candidate 087 / PR #100; PR #101 targets the Candidate 087 branch, not `main`.
- Verified gap: the purchase-order issue dashboard form did not send the `Idempotency-Key` already supported by `POST /api/commercial/purchase-orders/{order_id}/issue`, and the form did not prevent overlapping submissions.
- Implemented in `app/static/app.js`: sessionStorage-backed key scoped by company/order, SHA-256 fingerprint of company/order identity, stable replay after reload, isolated key scopes, request header, success/HTTP 409 cleanup only, preservation on uncertain network failures and in-flight button protection. `app/static/index.html` now explicitly marks the form button as submit.
- Regression coverage in `tests/test_dashboard.py`: key format/reuse, company/order isolation, reload persistence, scoped clearing and issue-form wiring/submit guard.
- No backend business rules, calculations, database schema, authorization, inventory logic or audit behavior changed.
- GitHub Actions run #49252596960 completed SUCCESS on the exact head in all jobs: Linux 223 passed / 37 skipped / 1 warning; Windows SQLite 223 passed / 37 skipped / 1 warning; PostgreSQL 16 integration SUCCESS.
- Docker app and PostgreSQL maintenance image builds passed. Docker Compose runtime smoke passed and confirmed application runtime database role `holding_app`.
- Windows launcher and standalone Portable EXE smoke passed; database initialization, authenticated health endpoint, dashboard HTML and API paths were verified.
- Source manifest verified 159/159; extracted source bundle manifest also verified 159 files. Windows Portable package SHA-256: `248e1219a8a7993c5ad4ff13e826348fabfc76338c1b3d20bf41caa567a51cb3`.
- Artifacts from run #49252596960: source bundle `16734717298`, source manifest `16733354544`, Windows Portable `16735185759`; expire 2027-01-13.
- Local full-suite execution was not completed in this container: PostgreSQL test collection requires the missing local `psycopg` dependency, and a non-PostgreSQL aggregate run exceeded the local execution limit. The exact branch was fully validated by the three successful GitHub Actions jobs above.
- PR #101 is OPEN / UNMERGED. Main remains at `a4c7fae2e170236595d1859374a579edee843a3e`; no candidate changes have been merged to main.
- Production GO-LIVE remains NO-GO pending independent review, production identity/TLS/secrets, WORM/off-site audit retention, backup/restore/DR rehearsal, 500+ user load/soak, security testing, browser E2E, UAT, monitoring and operational ownership.


## Checkpoint — 2026-12-14 (Candidate 089 CI verified)

- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Candidate: PR #102 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/102 (OPEN / UNMERGED).
- Branch: `feature/holding-smart-c089-rfq-quotation-ui-idempotency-2026-12-14`.
- Exact code head validated: `a937506ed015dd12b969c8dffb936a892d7443ef`; Candidate 089 is stacked on Candidate 088 / PR #101.
- Verified gap: API `POST /api/commercial/rfqs/{rfq_id}/quotations` already supported `Idempotency-Key`; supplier quotation dashboard form did not supply it and permitted overlapping writes.
- Implemented: browser key scoped by company/RFQ/supplier; SHA-256 fingerprint includes the normalized exact quotation payload; sessionStorage persistence; separate scopes for companies/RFQs/suppliers; stable replay on reload; key rotation on payload changes; clear only after success or definitive HTTP 409; retain through uncertain network/timeout/5xx; disable submit while in flight.
- Explicit submit button type added to quotation form. No server-side quote eligibility, RFQ state/deadline, authorization, amounts, uniqueness, schema or audit logic changed.
- Regression tests cover key reuse, scope isolation, payload rotation, reload, scoped clear, dashboard request header/submit guard; existing API test checks replay after RFQ closure, changed-payload 409 and single persisted quotation.
- GitHub Actions run #49255453024 completed SUCCESS: Linux 225 passed / 37 skipped / 1 warning; Windows SQLite 225 passed / 37 skipped / 1 warning; PostgreSQL 16 integration SUCCESS.
- Docker builds and Docker Compose runtime smoke passed; app DB identity was `holding_app`.
- Windows launcher and standalone Portable EXE smoke passed outside the source checkout.
- Source manifest 160/160 and extracted source archive manifest 160 files verified. Windows Portable ZIP SHA-256: `a3823a85cf31c37d85a9fdd95b33e6ff71ada76389940b8e9a98cb7d11692baf`.
- CI artifact IDs: source bundle `16735861038`, source manifest `16735122817`, Windows Portable `16736175808`, expiry 2027-01-13.
- Full local suite was not completed in this container because the local environment previously lacked psycopg and package-index network access. Exact candidate was verified by the three successful GitHub Actions jobs.
- PR #102 remains OPEN / UNMERGED and targets Candidate 088 / PR #101. Main remains `a4c7fae2e170236595d1859374a579edee843a3e`; no candidate code was merged to main.
- Organizational GO-LIVE remains NO-GO pending independent security review, production identity/TLS/secrets, audit/WORM retention, backup/restore/DR rehearsal, 500+ user load/soak, browser E2E, UAT, monitoring and operational ownership.


## Checkpoint — 2026-12-14 (Candidate 090 CI verified)

- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Candidate: PR #104 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/104 (OPEN / UNMERGED).
- Branch: `feature/holding-smart-c090-rfq-create-ui-idempotency-2026-12-14`.
- Application code head verified by GitHub Actions run #49268512421: `4a02568e9e8cc3d58760b63af58cd4fc99f8fff5`.
- Parent dependency: Candidate 089 / PR #102; PR #104 targets the Candidate 089 branch, not `main`.
- Verified gap: backend `POST /api/commercial/rfqs` already supported transaction-scoped `Idempotency-Key`, but RFQ creation UI did not send it and did not block overlapping submits.
- UI implementation: pending key scoped by company/RFQ number; SHA-256 fingerprint of full request; supplier IDs sorted numerically before hashing and POST to mirror the server's invitation-set semantics; pending key persisted in sessionStorage and replayed after reload; changed RFQ payload rotates the key; success or HTTP 409 clears only that scope; network/timeout/5xx uncertainty preserves it; submit button disabled during request.
- Explicit `type="submit"` added. No backend RFQ eligibility, company authorization, due-date checks, lifecycle, schema or audit behavior changed.
- Regression tests cover canonical invitation set order, stable replay, company/RFQ-number isolation, reload persistence, payload rotation, invalid stored-key repair, scoped clearing and form/header/in-flight wiring.
- GitHub Actions run #49268512421 completed SUCCESS: Linux **227 passed / 37 skipped / 1 warning**; Windows SQLite **227 passed / 37 skipped / 1 warning**; PostgreSQL 16 integration **SUCCESS**.
- Docker application and PostgreSQL maintenance image builds passed; Docker Compose smoke passed and confirmed runtime role `holding_app`.
- Windows launcher and standalone Portable EXE smoke passed outside source checkout.
- Source SHA-256 manifest **161/161** and extracted source archive manifest **161 files** verified. Windows Portable ZIP SHA-256: `4bcd62cbf469f5d19083989fc6fda5d9c9d88b0da0a8e7e5f9a8f6bd6b770e18`.
- CI artifacts: source bundle `16742595168`, source manifest `16742321256`, Windows Portable `16741524235`; expire 2027-01-13.
- Local targeted checks: dashboard RFQ-create tests **2 passed**; existing backend RFQ idempotency test **1 passed**; compileall and dashboard JS syntax checks passed.
- PR #104 remains OPEN / UNMERGED pending parent order and independent review. Main remains `a4c7fae2e170236595d1859374a579edee843a3e`; no candidate changes merged to main.
- Organizational GO-LIVE remains NO-GO pending independent security review, production SSO/MFA and TLS/secrets, immutable/off-site audit retention, backup/restore/DR rehearsal, 500+ concurrent user load/soak, browser E2E, UAT, monitoring and operational ownership.


## Checkpoint — 2026-12-14 (Candidate 091 and 092 CI verified)

### Candidate 091 — purchase-order create / award UI idempotency
- PR #105: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/105 (OPEN / UNMERGED).
- Branch: `feature/holding-smart-c091-purchase-order-create-ui-idempotency-2026-12-14`.
- CI run #49271278805 SUCCESS on code head `0b1c6bee669452d10d6355157dfccff677aeb903`.
- The dashboard purchase-order creation command now uses a company + normalized PO number scope and fingerprints the selected quotation and award rationale. It persists and reuses the key across reload/network uncertainty, rotates on changed payload, clears only on success or definitive HTTP 409, and blocks concurrent submits.
- Linux **229 passed / 37 skipped / 1 warning**; Windows SQLite **229 passed / 37 skipped / 1 warning**; PostgreSQL 16 integration SUCCESS; Docker Compose runtime smoke and Windows Portable smoke passed.
- Windows launcher and standalone EXE were verified outside the source checkout. Source manifest: 162/162. Portable SHA-256: `43620b3e21bb1a7b9a903ed48930e9506ffc374de48e000be79b312b30f2e71a`.
- No server award rules, company authorization, schema or audit semantics changed.

### Candidate 092 — robust RFQ close/cancel UI retry recovery
- PR #106: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/106 (OPEN / UNMERGED).
- Branch: `feature/holding-smart-c092-rfq-transition-ui-retry-recovery-2026-12-14`.
- CI run #49271720369 SUCCESS on code head `b76bbe15400cf7d9062e242ea678d4b855afa6ef`.
- The RFQ transition helper now merges persisted and in-memory state, reliably reuses keys when browser storage is unavailable, validates persisted key records, clears only the targeted action/company/RFQ scope, and clears a definitive HTTP 409 key while retaining the key for uncertain network/timeout/5xx outcomes.
- Linux **231 passed / 37 skipped / 1 warning**; Windows SQLite **231 passed / 37 skipped / 1 warning**; PostgreSQL 16 integration SUCCESS; Docker Compose and Windows Portable smoke passed.
- Runtime database role confirmed as `holding_app`. Windows launcher and standalone Portable EXE passed outside source checkout. Source manifest: **163/163**; extracted source manifest also verified 163 files. Windows Portable ZIP SHA-256: `83fa921afaae5ce37b25667dcf35ab659c8d6a33455b4962347f7af547482733`.
- Artifact IDs from CI run #49271720369: source bundle `16743260997`, source manifest `16743461613`, Windows Portable `16743510830`; expire 2027-01-13.
- No backend RFQ lifecycle or audit rules changed.

### Branch and release governance
- PR #105 is stacked on Candidate 090 / PR #104; PR #106 is stacked on Candidate 091 / PR #105.
- Main remains `a4c7fae2e170236595d1859374a579edee843a3e`. No Candidate 091/092 changes have been merged to main.
- The earlier Candidate PR chain must be independently reviewed and merged only in parent dependency order. Mergeability status is not a substitute for independent review.
- GO-LIVE remains NO-GO until independent security and permission review, SSO/MFA, TLS/secrets, immutable/off-site audit retention, backup/restore/DR rehearsal, 500+ concurrent user load/soak, browser E2E, UAT, monitoring and operational ownership are completed.

## Checkpoint — 2026-12-14 (Candidate 093 CI verified)

- Candidate: #093 — retry-safe stock transfer creation from the inventory dashboard.
- PR #107: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/107 (OPEN / UNMERGED).
- Branch: `feature/holding-smart-c093-stock-transfer-ui-idempotency-2026-12-14`.
- Code head verified by CI run #49273200364: `34a8a19296fb1a9957f1878686a981e52c9db9dc`.
- Parent dependency: Candidate 092 / PR #106; PR #107 targets the Candidate 092 branch.
- Implemented: browser idempotency key scoped by company/transfer number; SHA-256 fingerprint includes source/destination warehouses, notes and ordered item/quantity lines; sessionStorage replay; payload-change rotation; success/HTTP 409-only scoped cleanup; retain on uncertain network/timeout/5xx; in-flight submit protection.
- No backend inventory movement, balance, warehouse validation, authorization, transaction, schema or audit rules changed.
- CI run #49273200364 SUCCESS: Linux **233 passed / 37 skipped / 1 warning**; Windows SQLite **233 passed / 37 skipped / 1 warning**; PostgreSQL 16 integration SUCCESS.
- Docker images and Compose runtime passed; DB app role confirmed `holding_app`.
- Windows launcher and standalone Portable EXE smoke passed outside the source checkout.
- Source manifest **164/164** and extracted source archive manifest 164 files verified. Windows Portable ZIP SHA-256: `a0faea928539d0d927648ab0baef20cfbf6845d430847a0394edc05744a090e0`.
- CI artifacts: source bundle `16742104665`, source manifest `16743571807`, Windows Portable `16743961152`; expire 2027-01-13.
- PR #107 remains OPEN / UNMERGED. Main remains `a4c7fae2e170236595d1859374a579edee843a3e`; no Candidate 093 code is merged into main.
- GO-LIVE remains NO-GO pending independent security review, SSO/MFA/TLS/secrets, immutable/off-site audit retention, backup/restore/DR rehearsal, 500+ concurrent user load/soak, browser E2E, UAT, monitoring and operations ownership.

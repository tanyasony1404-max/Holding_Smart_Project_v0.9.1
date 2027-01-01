# دفتر ردیابی نیازمندی، پرامپ مرجع، کد و آزمون — Holding Smart

**شناسه:** HS-REQ-TRACE-001  
**تاریخ مبنا:** 2026-12-23  
**نسخه:** 1.0  
**وضعیت:** Ledger ردیابی قابل اعتبارسنجی؛ دامنه آن محدود به منابع بازیابی‌شده است.

## هدف

این دفتر الزامات قابل‌تأیید را از منبع/گفتگو به ماژول، فایل کد، آزمون خودکار، شواهد CI و تصمیم مالک وصل می‌کند. فایل داده مرجع `docs/requirement_prompt_traceability.json` است.

اعتبارسنجی:

```powershell
python -m scripts.validate_requirement_traceability
pytest -q tests/test_requirement_traceability.py
```

CI نیز این اعتبارسنجی را اجرا می‌کند.

## مدل شناسه‌ها

- `source_ids`: فقط سند مرجع، مانند FRAMEWORK-26، UAT-116، R218 و EXEC-DIR.
- `linked_requirement_ids`: الزام‌های Master Requirements، مانند MR-001 تا MR-015.
- `linked_uat_ids`: سناریوهای دقیق ثبت‌شده در Candidate116، مانند UAT-SEC-001 و UAT-PERF-001.
- `open_reference_ids`: هر مرجع باز از هر namespace (سند، الزام، UAT یا تصمیم مالک)؛ نوع هر شناسه در رجیستر مرجع قابل تشخیص است.
- `framework_ids`: پیوند از Master Requirement به بخش چارچوب صفر تا ۲۶.
- `source_paths` و `test_paths`: مسیرهای واقعی کد/آزمون در مخزن که اعتبارسنج فایل‌بودن آن‌ها را کنترل می‌کند.

## دامنه منابع بررسی‌شده

- چارچوب اصلی ۲۶‌بخشی مهندسی محصول: متن کامل و عنوان‌های بخش صفر تا ۲۶ خوانده شده است.
- Master Requirements Register: ۱۵ الزام پایه و تصمیم‌های باز خوانده شده است.
- Candidate116 Persian UAT: شناسه‌های CON/COM/SEC/UX/PERF/AI/ENG/RELEASE و سناریوها خوانده شده‌اند.
- R218 revision 23، R220 revision 8 و R219 jurisdiction mapping revision 2 خوانده شده‌اند.
- Architecture & Assurance Baseline 2026-12-16 و فرمان عدم تکرار Source-first خوانده شده‌اند.
- شاخه‌ها و PRهای Candidate117–137 و کد فعال قرارداد/بازرگانی بررسی شده‌اند؛ Candidate133 / CI #1399، Candidate134 / CI #1405، Candidate135 / CI #1411، Candidate136 / CI #1417 و Candidate137 / CI #1431 روی سرهای دقیق، هر چهار job را گذرانده‌اند.

## منبع امنیتی تکمیلیِ بررسی‌شده

- R105 — Security Master Meta-Prompt v9.0 Audit and Unified Security Engineering Baseline v1.1: متن کامل ۵۳۵ خط/۲۲ بخش در این ادامه خوانده شد؛ وضعیت خود سند PROPOSAL / NOT APPROVED / NOT IMPLEMENTED / NOT A CERTIFICATION است و با MASTER PROMPT 2.0 مستقل یکی نیست.

## محدودیت قطعی تاریخچه

آرشیو گفتگو در Dropbox وجود دارد، اما محتوای کامل ZIP در مسیر بازیابی فعلی از محدودیت اندازه پاسخ عبور می‌کند. موجودی/CRC/هش آرشیو معادل مرور خط‌به‌خط محتوای آن نیست. فایل مستقل و قابل‌تأیید برای `MASTER PROMPT 2.0` و `MASTER COMMAND` در Dropbox/Library search پیدا نشده است.

- بررسی کامل و کلمه‌به‌کلمه تمام تاریخچه انجام‌شده اعلام نمی‌شود.
- متن مستقل MASTER PROMPT 2.0 و MASTER COMMAND برابر UNKNOWN / NOT FOUND IN SEARCH باقی می‌ماند.
- فقط نیازهای ثبت‌شده در چارچوب، رجیستر نیازمندی، UAT و اسناد مرجع قابل بازیابی به کد/آزمون متصل می‌شوند.
- این دفتر برای منبع ناقابل‌دسترس الزام جدید اختراع نمی‌کند.

## قواعد تفسیر وضعیت

- `CI_VERIFIED_LIMITED`: آزمون مشخص روی commit/محیط مشخص موفق بوده؛ نه پذیرش کل سازمان یا انطباق کامل.
- `PARTIAL`: بخشی از قابلیت پیاده‌سازی شده یا بخشی از پذیرش باقی است.
- `DESIGN_PRESENT` / `GOVERNANCE`: طراحی یا تصمیم حاکمیتی موجود؛ اجرای کامل اثبات نشده.
- `OWNER_DECISION_REQUIRED`: سیاست، اختیار یا دامنه به تأیید مالک مجاز نیاز دارد.
- `MANUAL_UAT_REQUIRED`: تست خودکار به تنهایی پذیرش کاربران/فرایند را اثبات نمی‌کند.
- `TARGET_ONLY`: هدف مقیاس/کیفیت ثبت شده ولی آزمون پذیرش مربوط وجود ندارد.
- `NOT_IMPLEMENTED` / `NOT_ASSESSED`: پیاده‌سازی/ارزیابی قابل اثبات نیست.
- `UNKNOWN_SOURCE_NOT_RETRIEVED`: منبع یا متن هنوز بازیابی نشده است.

## به‌روزرسانی Candidate141 — ورود چندسندی — 2026-12-24

Candidate141 به‌صورت شاخهٔ مستقل روی Candidate140 ایجاد شد. قابلیت بارگذاری ۱ تا ۲۰ فایل در یک درخواست، پیش‌بررسی صرفاً خواندنی تکرار دقیق، اعتبارسنجی همهٔ فایل‌ها پیش از اولین write، محدودیت ۵۰ مگابایت برای مجموع بسته و write-intent مستقل برای هر فایل را اضافه می‌کند. برای هر فایل کلید idempotency از batch key و index ساخته می‌شود. پاسخ ۲۰۱ برای ایجاد کامل، ۲۰۰ برای replay کامل و ۲۰۷ برای نتیجهٔ جزئی است؛ در ۲۰۷ بخشی از فایل‌ها ممکن است از قبل commit شده باشند و نباید به‌عنوان rollback کامل تفسیر شود. retry باید همان batch key، ترتیب و بایت‌ها را حفظ کند. رابط فارسی چندفایلی، پیش‌بررسی SHA-256 و قفل ارسال دوبارهٔ فرم نیز به این جریان متصل شده‌اند.

آزمون‌ها مسیر پیش‌بررسی بدون ذخیره، duplicate داخل بسته و میان رکوردهای موجود، replay، تعارض محتوای تغییر یافته، رد کل بسته قبل از write در صورت فایل نامعتبر، محدودیت بیش از ۲۰ فایل، سقف مجموع حجم، خطای lookup پس از commit و محافظت در برابر دوبارکلیک را پوشش می‌دهند. آزمون PostgreSQL 16 و E2E مرورگر نیز اضافه شده‌اند. CI #1528 روی head دقیق `3df9655f2cf07aaaf2acbbad1b7b94308a9bed72` هر چهار job را موفق گذراند: Linux/SQLite با ۳۳۶ passed، ۶۰ skipped و ۱ warning؛ PostgreSQL16؛ Chromium E2E؛ Windows Portable/installer با تأیید ۱٬۵۱۲ هش SHA-256.

**رکورد ردیابی:** MR-016 / UAT-BATCH-DOCUMENT-INGESTION / CAND-141-PR156. OCR، full-text search، ZIP عمومی برای مهاجرت داده، malware scanning و مدل مستقل بیمه همچنان پیاده نشده‌اند؛ پیش‌بررسی ZIP پیوست قرارداد در Candidate142 به‌صورت دامنهٔ محدود جدا ثبت شده است.

## به‌روزرسانی SMART MASTER و Candidate140 — 2026-12-24

پرامپت جدید کاربر به‌عنوان منبع SMART-MASTER-2026-12-24 ثبت شد. سه ردیف جدید به دفتر افزوده شد:

- MR-016: بایگانی اسناد، OCR فارسی/انگلیسی، جست‌وجو و تشخیص تکرار — PARTIAL؛ بارگذاری رمزگذاری‌شده، پیش‌بررسی SHA-256 دقیق، بارگذاری دسته‌ای محدود و رابط چندفایلی فارسی اضافه شده‌اند؛ OCR/FTS/semantic، ZIP/bulk migration و malware scanning هنوز پیاده نشده‌اند.
- MR-017: مهاجرت دسته‌ای Excel/CSV و تطبیق رکوردها — PARTIAL؛ Candidate142/PR #157 واردسازی محدود CSV تأمین‌کنندگان را با preview بدون ثبت، نگهداری رمزگذاری‌شده منبع/ردیف، دفتر append-only، تصمیم تکرار انسانی، ثبت ردیفی و کنترل tenant در SQLite/PostgreSQL پیاده و CI کرده است. Candidate145.3 اکنون migration 044 را پیش از OCR migration 045 در خط یکپارچه قرار داده است؛ exact-head CI این ادغام هنوز در انتظار است. XLSX، ZIP عمومی، mapping عمومی، واردسازی قرارداد و reconciliation چنددامنه‌ای کامل نیستند.
- MR-018: دامنه مستقل بیمه‌گذاران، املاک، پروژه‌ها، بیمه‌نامه‌ها، الحاقیه‌ها و خسارت‌ها — NOT_IMPLEMENTED؛ درخواست ثبت شده اما هیچ schema یا گردش‌کار بیمه‌ای ادعای پیاده‌سازی ندارد. این دامنه باید از قرارداد و امور بازرگانی مستقل بماند.

Candidate140 / PR #155 قابلیت پیش‌بررسی فقط‌خواندنی محتوای تکراری بر اساس SHA-256 و index شرکت/هش را اضافه می‌کند؛ merge/delete خودکار ندارد. وضعیت CI باید فقط بر اساس head دقیق Candidate140 ثبت شود.

## به‌روزرسانی Candidate142 — پیش‌بررسی ZIP پیوست قرارداد — 2026-12-24

Candidate142 به‌صورت شاخهٔ مستقل روی head مستندات/PR Candidate141 ایجاد شده است. API `POST /api/contracts/{contract_id}/documents/archive-import?company_id=...` یک ZIP را به‌صورت in-memory بررسی می‌کند و تا پیش از `confirm=true` هیچ document record، encrypted object، write-intent یا mutation audit ایجاد نمی‌کند. پیش‌بررسی، SHA-256، مسیر archive، نوع فایل، تکرار دقیق در شرکت/بسته و موارد rejected را گزارش می‌کند.

کنترل‌های ZIP شامل سقف ۵۰ MiB فایل فشرده، ۱۰۰ ورودی central directory، ۲۰ فایل سند، ۱۰ MiB هر فایل، ۵۰ MiB مجموع محتوای بازشده، expansion ratio حداکثر ۲۰۰، روش‌های فشرده‌سازی allow-list، رد ZIP رمزگذاری‌شده، مسیر traversal/absolute/drive/colon/backslash، duplicate path، symlink و فایل ویژه است. فقط PDF/DOCX/XLSX/PNG/JPEG با signature معتبر آماده ثبت می‌شوند. پس از تأیید انسان، هر فایل از store رمزگذاری‌شده و write-intent/idempotency مستقل استفاده می‌کند؛ partial result غیراتمی است و retry باید همان ZIP و همان Idempotency-Key را حفظ کند.

رابط فارسی انتخاب ZIP، preview، لغو بدون write و تأیید برای import را دارد. آزمون‌های SQLite، PostgreSQL16 و Chromium برای preview/no-write، duplicate، confirm، replay، partial retry، path traversal، symlink، archive size/ratio و invalid entries افزوده شده‌اند. این ویژگی فقط ZIP پیوست‌های قرارداد است؛ ZIP عمومی برای مهاجرت داده، Excel/CSV mapping، antivirus/malware scanning، OCR و FTS هنوز پیاده نشده‌اند. وضعیت exact-head CI Candidate142 تا اجرای چهار job موفق باز است و در شمار شواهد CI موفق قرار نمی‌گیرد.

**ردیابی:** MR-016 / UAT-ZIP-DOC-IMPORT / CAND-142-ZIP-BRANCH / CAND-143-PR158.

## شمار ردیف‌های ردیابی

دفتر به‌صورت خودکار تعداد ۱۳ سند منبع ثبت‌شده، ۲۷ بخش چارچوب، ۱۸ الزام Master Requirements، ۱۴ سناریوی UAT گروه‌بندی‌شده، ۱۳ رکورد Candidate/PR و ۱۰ شاهد CI دقیق را کنترل می‌کند. ۸ تصمیم مالک باز و ۳ محدودیت تاریخچه جدا ثبت شده‌اند.

## وضعیت انتشار

Candidate130 (CI #1381)، Candidate131 (CI #1386)، Candidate133 (CI #1399)، Candidate134 (CI #1405)، Candidate135 (CI #1411)، Candidate136 (CI #1417) و Candidate137 (CI #1431) روی commitهای دقیق در چهار job موفق شده‌اند. Candidate133: Linux/SQLite ۳۲۳ passed، ۵۸ skipped و ۱ warning؛ Candidate135: ۳۲۶ passed، ۵۸ skipped و ۱ warning؛ Candidate137: ۳۲۷ passed، ۵۹ skipped و ۱ warning. PostgreSQL16، Chromium احراز هویت‌شده و Windows Portable/out-of-checkout smoke نیز PASS. این موفقیت‌ها شواهد محدود مهندسی هستند. پذیرش UAT دستی، امنیت مستقل، آزمون بار بیش از ۲۰ شرکت/۵۰۰ کاربر، تصمیم‌های حقوقی/تدارکات، SSO/MFA، WORM و DR هنوز بازند. `GO-LIVE=NO-GO`.

Candidate140 / PR #155 در CI #1475 روی head دقیق موفق شده است (۳۲۹ passed، ۶۰ skipped، ۱ warning و چهار job موفق). Candidate141 / PR #156 در CI #1528 روی head کد/تست دقیق `3df9655f2cf07aaaf2acbbad1b7b94308a9bed72` چهار job را با موفقیت گذراند: Linux/SQLite با ۳۳۶ passed، ۶۰ skipped و ۱ warning؛ PostgreSQL 16؛ Chromium E2E شامل بارگذاری چندفایلی؛ Windows SQLite/launcher/auto-port/Portable EXE خارج از سورس و نصب‌گر پیش‌فرض Candidate141 با تطبیق ۱٬۵۱۲ هش SHA-256. لینک: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51456317950. قفل دوبارارسال فرم و fallback امن lookup تکرار پس از commit نیز در همین head آزموده شدند. PR همچنان Draft/Open/Unmerged است و main تغییر نکرده است.

Candidate142 / PR #157 در شاخهٔ جداگانه قرار دارد؛ کد و تست ZIP preflight/import پیاده‌سازی شده، اما CI exact-head چهارمسیره هنوز اجرا نشده و هیچ ادعای PASS برای آن ثبت نمی‌شود. PR پس از تکمیل آزمون‌ها Draft/Open/Unmerged خواهد ماند.

درصد کل پروژه محاسبه نشده است؛ WBS وزن‌دار و معیار رسمی baseline/denominator تصویب نشده است.

## اصلاح ردیابی شاخه‌ها و Candidate143 / Candidate144 — 2026-12-24

تطبیق زنده GitHub نشان داد PR #157 مسیر جداگانهٔ Candidate142 برای واردسازی CSV تأمین‌کنندگان است (migration 044) و شاخه ZIP پیوست قرارداد PR #157 نیست. شاخه ZIP مستقل با نام `feature/candidate-142-zip-document-preflight-2026-12-24` باقی مانده و PR #158 Candidate143 روی آن ساخته شده است. هیچ‌یک از این شاخه‌ها به main ادغام نشده‌اند.

Candidate143 با Commit دقیق `c0f1d0300c8fdb89be31b6666f716001cf9b5c25` در CI #1635 هر چهار job را با موفقیت گذرانده است: Linux/SQLite و Docker PostgreSQL smoke، PostgreSQL 16 integration، Chromium E2E و Windows Portable/installer. PR #158 همچنان Draft/Open/Unmerged است.

Candidate144 به‌عنوان ادامهٔ زنجیره اسناد روی Candidate143 ایجاد شده است. این slice صف tenant-scoped استخراج، اتصال نتیجه به SHA-256 سند اصل، اجاره worker، ذخیره رمزگذاری‌شده متن خام/بازبینی‌شده، بازبینی یک‌باره مدیر و migration 045 را فراهم می‌کند. Candidate144 هنوز CI-verified نیست و هنوز موتور واقعی Tesseract، تبدیل صفحه PDF/تصویر، FTS و جست‌وجوی معنایی را اجرا نمی‌کند؛ وضعیت MR-016 همچنان PARTIAL باقی می‌ماند.

## Candidate144 exact-head validation update — 2026-12-24

Candidate144 queue/provenance/review implementation passed exact-head CI #1662 on `cd3070f16766cd2224f493a11924b47c58ab1aea`. All four jobs passed: Linux/SQLite full pytest and Docker PostgreSQL runtime smoke, PostgreSQL 16 integration, authenticated Chromium E2E, and Windows SQLite/launcher/occupied-port auto-selection/Portable EXE outside checkout/archive/guided installer. PR #159 remains Draft/Open/Unmerged.

Candidate144 remains PARTIAL for MR-016: encrypted extraction provenance queue, leases and manager review are implemented and tested; actual Tesseract process execution, PDF/image OCR, language packs, full-text/semantic search and malware scanning remain separate requirements. This candidate must not be represented as completed OCR or search.

## Candidate145.2 exact-head validation and Candidate145.3 integration — 2026-12-25

Candidate145.2 PR #163 passed exact-head CI #1709 on `a7ef9e07761b002cdfb95ae28303dc10dabed58e`: all five jobs passed, main pytest 375 passed / 62 skipped / 2 warnings, PostgreSQL 16, authenticated Chromium, OCR engine smoke and Windows portable/installer smoke. Windows occupied-port verification selected port 63045 and verified the installer manifest for 1513 files. PR #163 remains Draft/Open/Unmerged.

Candidate145.3 integration branch `feature/candidate-145-3-supplier-csv-ocr-integrated-2026-12-25` carries the supplier CSV feature from PR #157 into the Candidate145.2/OCR chain. The fresh-install migration order is 044 supplier import followed by 045 extraction provenance/OCR. Candidate145.3 adds a CSV formula-prefix guard for phone values while retaining valid international plus-prefixed numbers, and adds a regression test. Its exact-head CI and release artifact remain pending until the integrated branch is pushed and verified.

The requirement register remains PARTIAL for MR-017: supplier CSV is a bounded first migration slice; Excel/XLSX, general ZIP/ETL, contract imports, generic mapping/reconciliation, manual UAT and owner-approved rollback remain incomplete. Candidate145.3 must not backfill migration 044 into any database whose recorded history already includes 045; inspect actual `schema_migrations` and prepare a reviewed forward-only migration instead.



## Candidate176 — گسترش واردسازی تأمین‌کنندگان به XLSX — 2027-01-01

Candidate176 ورودی XLSX استاندارد را به مسیر موجود supplier import اضافه می‌کند؛ preview پیش از ثبت، نگهداری رمزگذاری‌شده فایل/ردیف، دفتر تغییرناپذیر، کنترل tenant، تصمیم انسانی درباره موارد مشابه و commit قابل replay بدون تغییر می‌مانند. ورودی XLSX به یک کاربرگ قابل‌مشاهده، بدون فرمول و ادغام سلول محدود است؛ اجزای ZIP و فایل از نظر تعداد/حجم/نسبت فشرده‌سازی/مسیر/تکرار کنترل می‌شوند. شناسه‌های عددی بدون سلول Text یا قالب صفر صریح رد ردیفی می‌شوند تا صفر آغازین بی‌صدا از بین نرود. این توسعه migration جدیدی ندارد؛ از migration 044 و دفتر موجود استفاده می‌کند.

**مرز MR-017:** CSV + XLSX تأمین‌کنندگان اکنون یک مسیر محدود دارند؛ XLS قدیمی، XLSX چندبرگه، mapping عمومی، واردسازی قرارداد، reconciliation بین دامنه‌ها و UAT دستی هنوز باز هستند.


## Candidate176 exact-head CI verification — 2027-01-01

Candidate176 روی شاخه مستقل \`feature/candidate-176-controlled-supplier-xlsx-import-2027-01-01\` با commit \`c41bd3aebadb5b8980717a1165dc6c8046818b65\` در GitHub Actions CI #1902 / run \`53190893729\` هر پنج job را با موفقیت گذراند. Linux: 538 passed / 68 skipped / 3 warnings؛ Windows SQLite: 519 passed / 87 skipped / 3 warnings؛ PostgreSQL 16 smoke: 250 کاربر در 250 شرکت، 500 write موفق و 500 cross-tenant denial؛ browser E2E و OCR image/PDF smoke نیز موفق شدند. Docker Compose، ClamAV/EICAR و سخت‌سازی runtime کارگر OCR نیز در Linux CI موفق شدند.

اصلاح مسیر CSV/XLSX پس از کشف اختلاف 422 در CI #1900 انجام شد: هر endpoint اکنون فقط پسوند متناظر خود را قبول می‌کند؛ CI #1902 این کنترل را در Linux و Windows پوشش داد. Manifest سورس 297/297 و Portable checksum 1745/1745 بدون mismatch بودند. این شواهد محدود CI هستند؛ MR-017 همچنان PARTIAL و GO-LIVE = NO-GO باقی می‌ماند.

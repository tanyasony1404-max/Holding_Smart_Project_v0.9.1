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

**رکورد ردیابی:** MR-016 / UAT-BATCH-DOCUMENT-INGESTION / CAND-141-PR156. OCR، full-text search، ZIP/data migration، malware scanning و مدل مستقل بیمه همچنان پیاده نشده‌اند.

## به‌روزرسانی Candidate142 — مهاجرت کنترل‌شدهٔ CSV تأمین‌کنندگان — 2026-12-24

Candidate142 / PR #157 یک برش محدود از MR-017 را پیاده می‌کند: preview بدون ثبت، نگهداری رمزگذاری‌شدهٔ فایل اصلی و payload ردیف‌ها، batch/row/decision/result/event append-only، تشخیص تکرار کد تأمین‌کننده و شناسه ملی، تصمیم انسانی، ثبت ردیفی و کنترل tenant در SQLite/PostgreSQL. فقط CSV تأمین‌کنندگان پشتیبانی می‌شود؛ XLSX، ZIP، mapping عمومی، واردسازی قراردادها و reconciliation چنددامنه‌ای هنوز باز هستند.

CI #1614 روی head دقیق `0dabb6727c33968912f8978f272db97f041f8eab` چهار job را با موفقیت گذراند:
- Linux/SQLite: 341 passed، 61 skipped، 1 warning؛ validator شامل 27 بخش چارچوب، 18 الزام، 13 سناریوی UAT، 12 Candidate/PR و 10 شاهد CI قبلی.
- PostgreSQL 16: migration 044، FORCE RLS، مجوزهای حداقلی، رمزگذاری منبع و ردیف، تصمیم/ثبت/لغو و backup/restore.
- Chromium احراز هویت‌شده: preview، تصمیم تکرار، دریافت منبع، لغو و عدم ایجاد رکورد ناخواسته.
- Windows: 341 passed، 61 skipped، 1 warning؛ launcher/پورت آزاد، EXE خارج از checkout و نصب‌گر Candidate142 با تأیید 1,512 هش SHA-256.

**رکورد ردیابی:** MR-017 و UAT-DATA-IMPORT-RECONCILIATION همچنان PARTIAL هستند؛ Candidate142 محدود و supplier-only است و UAT دستی هنوز لازم است. Candidate141 و Candidate142 هر دو Draft/Open/Unmerged هستند و main تغییر نکرده است.

## به‌روزرسانی SMART MASTER و Candidate140 — 2026-12-24

پرامپت جدید کاربر به‌عنوان منبع SMART-MASTER-2026-12-24 ثبت شد. سه ردیف جدید به دفتر افزوده شد:

- MR-016: بایگانی اسناد، OCR فارسی/انگلیسی، جست‌وجو و تشخیص تکرار — PARTIAL؛ بارگذاری رمزگذاری‌شده، پیش‌بررسی SHA-256 دقیق، بارگذاری دسته‌ای محدود و رابط چندفایلی فارسی اضافه شده‌اند؛ OCR/FTS/semantic، ZIP/bulk migration و malware scanning هنوز پیاده نشده‌اند.
- MR-017: مهاجرت دسته‌ای Excel/CSV و تطبیق رکوردها — PARTIAL؛ خروجی/گزارش وجود دارد، واردسازی با mapping/dry-run/reconciliation کامل نیست.
- MR-018: دامنه مستقل بیمه‌گذاران، املاک، پروژه‌ها، بیمه‌نامه‌ها، الحاقیه‌ها و خسارت‌ها — NOT_IMPLEMENTED؛ درخواست ثبت شده اما هیچ schema یا گردش‌کار بیمه‌ای ادعای پیاده‌سازی ندارد. این دامنه باید از قرارداد و امور بازرگانی مستقل بماند.

Candidate140 / PR #155 قابلیت پیش‌بررسی فقط‌خواندنی محتوای تکراری بر اساس SHA-256 و index شرکت/هش را اضافه می‌کند؛ merge/delete خودکار ندارد. وضعیت CI باید فقط بر اساس head دقیق Candidate140 ثبت شود.

## شمار ردیف‌های ردیابی

دفتر به‌صورت خودکار تعداد ۱۳ سند منبع ثبت‌شده، ۲۷ بخش چارچوب، ۱۸ الزام Master Requirements، ۱۳ سناریوی UAT گروه‌بندی‌شده، ۱۳ رکورد Candidate/PR و ۱۱ شاهد CI دقیق را کنترل می‌کند. ۸ تصمیم مالک باز و ۳ محدودیت تاریخچه جدا ثبت شده‌اند.

## وضعیت انتشار

Candidate130 (CI #1381)، Candidate131 (CI #1386)، Candidate133 (CI #1399)، Candidate134 (CI #1405)، Candidate135 (CI #1411)، Candidate136 (CI #1417) و Candidate137 (CI #1431) روی commitهای دقیق در چهار job موفق شده‌اند. Candidate133: Linux/SQLite ۳۲۳ passed، ۵۸ skipped و ۱ warning؛ Candidate135: ۳۲۶ passed، ۵۸ skipped و ۱ warning؛ Candidate137: ۳۲۷ passed، ۵۹ skipped و ۱ warning. PostgreSQL16، Chromium احراز هویت‌شده و Windows Portable/out-of-checkout smoke نیز PASS. این موفقیت‌ها شواهد محدود مهندسی هستند. پذیرش UAT دستی، امنیت مستقل، آزمون بار بیش از ۲۰ شرکت/۵۰۰ کاربر، تصمیم‌های حقوقی/تدارکات، SSO/MFA، WORM و DR هنوز بازند. `GO-LIVE=NO-GO`.

Candidate140 / PR #155 در CI #1475 روی head دقیق موفق شده است (۳۲۹ passed، ۶۰ skipped، ۱ warning و چهار job موفق). Candidate141 / PR #156 در CI #1528 روی head کد/تست دقیق `3df9655f2cf07aaaf2acbbad1b7b94308a9bed72` چهار job را با موفقیت گذراند: Linux/SQLite با ۳۳۶ passed، ۶۰ skipped و ۱ warning؛ PostgreSQL 16؛ Chromium E2E شامل بارگذاری چندفایلی؛ Windows SQLite/launcher/auto-port/Portable EXE خارج از سورس و نصب‌گر پیش‌فرض Candidate141 با تطبیق ۱٬۵۱۲ هش SHA-256. لینک: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51456317950. قفل دوبارارسال فرم و fallback امن lookup تکرار پس از commit نیز در همین head آزموده شدند. PR همچنان Draft/Open/Unmerged است و main تغییر نکرده است.

Candidate142 / PR #157 در CI #1614 روی head دقیق `0dabb6727c33968912f8978f272db97f041f8eab` هر چهار job را موفق گذراند: Linux/SQLite و Windows هر کدام ۳۴۱ passed، ۶۱ skipped و ۱ warning؛ PostgreSQL16؛ Chromium E2E واردسازی CSV تأمین‌کنندگان؛ Windows Portable/installer Candidate142 با کنترل ۱٬۵۱۲ SHA-256. این فقط پذیرش محدود Supplier CSV است؛ Excel/XLSX، ZIP، واردسازی قرارداد، OCR، جست‌وجوی متن و دامنه بیمه باز هستند. PR #157 همچنان Draft/Open/Unmerged است. لینک: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51467600334.

درصد کل پروژه محاسبه نشده است؛ WBS وزن‌دار و معیار رسمی baseline/denominator تصویب نشده است.

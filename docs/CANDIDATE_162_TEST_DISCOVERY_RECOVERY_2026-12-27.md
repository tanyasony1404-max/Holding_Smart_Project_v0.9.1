# Candidate162 — بازیابی آزمون‌های shadow‌شده و جلوگیری از نام تکراری — 2026-12-27

## یافته ممیزی

در سورس Candidate161، چند تابع `test_*` در سطح ماژول با نام تکراری تعریف شده بود. Python هنگام import فقط binding آخر را نگه می‌دارد؛ تعریف قبلی بی‌صدا از namespace حذف می‌شود و pytest آن را collect نمی‌کند. اسکن AST چهار سناریوی قبلاً shadow‌شده را در دو فایل پیدا کرد:

- `tests/test_documents.py`: سه تعریف قدیمی‌تر برای گزارش duplicateهای دقیق در batch upload، رد payload ترکیبی نامعتبر بدون نوشتن جزئی و رد بیش از ۲۰ فایل.
- `tests/test_postgres_integration.py`: سناریوی ایجاد قرارداد از template رسمی و تکمیل approvalهای متمایز، که با سناریوی جداگانه انتشار template هم‌نام شده بود.

## اصلاح Candidate162

- برای هر چهار سناریوی قبلی نام یکتا انتخاب شد تا هر دو رفتار حفظ شوند.
- تست batch اسناد یک انتظار ناپایدار را نشان داد: ترتیب فهرست اسناد با ترتیب ورودی batch تضمین نشده است. assertion به مقایسه مجموعه شناسه‌ها تغییر کرد؛ ترتیب نتایج خود batch همچنان به‌طور جداگانه بررسی می‌شود.
- `tests/test_test_suite_integrity.py` افزوده شد؛ این تست AST فایل‌های pytest را در scope ماژول و کلاس اسکن می‌کند و نام تکراری `test_*` را در CI شکست می‌دهد.
- منطق کسب‌وکار، schema و migrationها در Candidate162 تغییر نکرده‌اند.

## شواهد محلی

- `python -m pytest -q tests/test_test_suite_integrity.py tests/test_documents.py tests/test_migration_runner_policy.py`: **39 passed**.
- `tests/test_documents.py` اکنون 29 تست قابل جمع‌آوری دارد؛ تست integrity نیز یک تست است.
- `python -m scripts.validate_requirement_traceability`: PASS؛ 33 framework sections پس از ثبت Candidate162.
- `python -m scripts.validate_standards_register`: PASS؛ 36 استاندارد، 21 کنترل، 10 تصمیم باز و 9 release gate.
- `python -m compileall -q app scripts migrations tests`: PASS.
- JSON رجیستر نیازمندی‌ها و YAML فایل‌های CI و Compose parse شدند.
- PostgreSQL integration test فایل از نظر syntax کامپایل شد، اما درایور `psycopg`/PostgreSQL runtime در محیط محلی موجود نیست؛ بنابراین هیچ آزمون PostgreSQL برای Candidate162 به‌عنوان PASS ادعا نمی‌شود.

## محدودیت و وضعیت انتشار

Candidate162 یک اصلاح کیفیت آزمون در snapshot محلی مبتنی بر Candidate161 است؛ branch، commit، PR و exact-head CI هنوز ایجاد/اجرا نشده‌اند. `main` تغییر نکرده است. Docker، PostgreSQL16، browser E2E، OCR واقعی، Windows Portable، آزمون بار و UAT حقوقی همچنان نیازمند CI یا محیط اختصاصی هستند. `GO-LIVE = NO-GO` و درصد رسمی کل پروژه به‌دلیل نبود WBS وزن‌دار مصوب `NOT CERTIFIED` می‌ماند.

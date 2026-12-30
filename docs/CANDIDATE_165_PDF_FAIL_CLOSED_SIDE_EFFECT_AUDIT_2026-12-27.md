# Candidate165 — اثبات نبود اثر جانبی در خطای وابستگی PDF فارسی — 2026-12-27

## شکاف کشف‌شده
آزمون Candidate164 فقط نبود اولین بسته (`arabic-reshaper`) را شبیه‌سازی می‌کرد. چون در تابع renderer هر دو وابستگی در یک try/import block بارگذاری می‌شوند، مسیر مستقل نبود `python-bidi` به‌طور صریح آزموده نشده بود. همچنین تست قبلی خالی بودن فهرست اسناد را بررسی می‌کرد، اما عدم ایجاد write-intent و audit event تولید سند را مستقیماً نمی‌شمرد.

## تغییر اجرایی و آزمون
- بارگذاری وابستگی‌ها از `builtins.__import__` ضمنی به helper مشخص `_import_module` در `app/pdf_generation.py` منتقل شد؛ دو مرحله Import مستقل هستند و نوع خطا اکنون `distribution` مفقود را مشخص می‌کند.
- endpoint در پاسخ HTTP 503، بسته مشخص مفقود را در متن خطا می‌آورد و در عین حال نام هر دو وابستگی نصب‌شونده را برای راهنمایی حفظ می‌کند.
- آزمون به دو سناریوی parameterized تقسیم شد: فقط `arabic_reshaper` غایب، یا `arabic_reshaper` حاضر و `bidi` غایب.
- در سناریوی دوم، یک ماژول جایگزین کنترل‌شده برای `arabic_reshaper` فراهم می‌شود تا import واقعاً به نقطه‌ی `python-bidi` برسد؛ بنابراین نتیجه به وضعیت نصب پکیج در میزبان تست وابسته نیست.
- پیش و پس از درخواست، تعداد `document_write_intents` همان قرارداد و تعداد رخدادهای `contract.document_generated` شرکت مقایسه می‌شود.
- علاوه بر HTTP 503، عدم وجود سند و نبود هدر `X-Document-Write-Intent` نیز کنترل می‌شود.
- هیچ migration یا schemaای تغییر نکرده است؛ علاوه بر test hardening، helper بارگذاری dependency در renderer و پیام خطای دقیق‌تر endpoint نیز تغییر کرده‌اند.

## شواهد محلی
- هر دو شاخه‌ی missing dependency: **2 passed**.
- این تست مستقل از نصب واقعی هر دو کتابخانه است؛ به‌خودی‌خود صحت تولید PDF فارسی را اثبات نمی‌کند.
- `pytest --collect-only -vv`: **451 tests collected in 2.05s**. `validate_requirement_traceability` و `validate_standards_register` و `compileall` موفق شدند. Manifest شامل 277 فایل با موفقیت verify شد.
- اجرای 50 تستی ترکیبی doc-generation و document/archive در 100 ثانیه به تست طولانی گردش بایگانی رسید و timeout شد؛ این run به‌عنوان PASS گروهی ثبت نمی‌شود. Full pytest نیز تأیید نشده است.

## وضعیت و محدودیت
Candidate165 بر پایه سورس Candidate164 ساخته شده و local-only است. GitHub branch/PR/exact-head CI روی Candidate165 وجود ندارد؛ `main` untouched است. PDF فارسی واقعی، PostgreSQL 16، Docker، browser E2E، OCR فارسی، Windows Portable/installer و UAT حقوقی همچنان گیت‌های باز هستند. `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

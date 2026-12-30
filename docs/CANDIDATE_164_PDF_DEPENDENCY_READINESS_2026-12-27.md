# Candidate164 — پاسخ کنترل‌شده به نبود وابستگی‌های PDF فارسی — 2026-12-27

## شکاف کشف‌شده
- در محیط توسعه Candidate163، دو سناریوی واقعی تولید PDF به‌دلیل نصب‌نبودن بسته‌های الزامی `arabic-reshaper` و `python-bidi` با پاسخ HTTP 500 متوقف شدند؛ تولید DOCX در همین محیط موفق بود.
- این دو بسته در `pyproject.toml` به‌عنوان وابستگی‌های اجرایی الزامی تعریف شده‌اند. بنابراین نبود آن‌ها نشانه محیط ناقص است، نه مجوز حذف/skip آزمون PDF یا ادعای صحت خروجی فارسی.

## تغییر اجرایی
- در `app/pdf_generation.py` نوع استثنای مشخص `PdfTextShapingDependencyError` تعریف شد تا نبود موتور شکل‌دهی/راست‌به‌چپ از سایر خطاهای داخلی renderer تفکیک شود.
- در مسیر `POST /api/contracts/{id}/documents/generate-pdf` این وضعیت با HTTP 503 و پیام روشن نصب `arabic-reshaper` و `python-bidi` گزارش می‌شود؛ خطاهای غیرمرتبط renderer همچنان 500 هستند.
- پاسخ 503 قبل از ایجاد write intent، ذخیره سند رمزگذاری‌شده یا ثبت رخداد سند صادر می‌شود؛ کاربر پس از اصلاح محیط می‌تواند درخواست را دوباره اجرا کند.
- آزمون regression با شبیه‌سازی ImportError وابستگی‌ها، 503، ذکر نام بسته‌ها و عدم ثبت سند را کنترل می‌کند.

## شواهد و محدودیت‌ها
- تست جدید `test_pdf_generation_reports_service_unavailable_when_rtl_dependencies_are_missing` موفق شد؛ مسیر 503 و عدم ذخیره سند تأیید شد.
- در `tests/test_document_generation.py` تعداد 17 تست DOCX/غیر PDF موفق، دو سناریوی PDF واقعی skip و تست جدید missing-dependency موفق شد. `tests/test_document_ocr_live_engine.py` نیز PDF دوصفحه‌ای و OCR انگلیسی را موفق اجرا کرد؛ تست fixture تصویر فارسی به‌علت نبود shaping dependencies skip شد.
- کل 450 مورد pytest در 11 اجرای گروهی مستقل پوشش داده شدند: A **34/0 skip**؛ B1 **42/0**؛ B2 **37/0**؛ C1 **54/0**؛ C2 **37 passed / 2 skipped**؛ D1 **40/0**؛ D2 **29/0**؛ D3 **30/0**؛ E1 **54/0**؛ E2 **47 passed / 1 skipped**؛ E3 **35 passed / 8 skipped**. جمع گروهی: **439 passed، 11 skipped، صفر failure**. این پوشش گروهی full pytest یک‌پارچه با exit code واحد نیست؛ یک اجرای verbose کل suite در پنجره اجرا کامل نشد.
- 11 مورد skip مربوط به قابلیت‌های محیطی/وابستگی است؛ در میان آن‌ها PostgreSQL-only، مرورگر، آزمون PDF فارسی و fixture OCR فارسی قرار دارند. `psycopg`, PostgreSQL16 و Docker در runtime حاضر نیستند. 2 سناریوی تولید PDF واقعی در محیط فعلی به‌جای fail، با دلیل شفاف skip می‌شوند و تست جداگانه 503 نبود dependency را پوشش می‌دهد.
- بسته‌های `arabic-reshaper` و `python-bidi` در محیط فعلی نصب نیستند و cache محلی wheel نیز پیدا نشد؛ در نتیجه تولید PDF واقعی فارسی با این runtime تأیید نشده است. در CI `pip install -e ".[dev]"` وابستگی‌های الزامی pyproject را نصب می‌کند؛ بنابراین آن سناریوها در runner کامل باید اجرا شوند، نه skip.
- اجرای verbose کل suite collection را با موفقیت به 449 مورد رساند و از 20% نخست گذشت، اما در پنجره اجرای موجود کامل نشد. PostgreSQL/Docker، Browser E2E، OCR engine، Windows Portable و exact-head CI نیز روی Candidate164 اجرا نشده‌اند.

## مرز انتشار و منشأ
- Candidate164 بر پایه سورس محلی Candidate163 ساخته شده است؛ commit مستقل GitHub ندارد، branch/PR ایجاد نشده و `main` untouched است.
- Migration یا schema تغییر نکرده است.
- بسته ZIP محلی ساخته و CRC/SHA-256 آن راستی‌آزمایی می‌شود؛ تا زمان upload تأییدشده، ذخیره باینری در Dropbox ادعا نمی‌شود.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

## گام بعد
1. نصب وابستگی‌های اجباری با `pip install -e '.[dev]'` یا `pip install arabic-reshaper python-bidi` در runner دارای اینترنت/package mirror و اجرای دو تست PDF واقعی همراه با بررسی متن استخراج‌شده/چینش RTL.
2. اجرای گروه‌های باقی‌مانده test suite تا تکمیل full run با dependency-complete environment.
3. اجرای PostgreSQL 16 exact-head CI، browser E2E، OCR smoke و Windows Portable/installer.

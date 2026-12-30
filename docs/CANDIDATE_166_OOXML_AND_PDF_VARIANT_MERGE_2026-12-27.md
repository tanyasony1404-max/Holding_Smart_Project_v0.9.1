# Candidate166 — ادغام OOXML و PDF فارسی — 2026-12-27

## مبنای نسخه و رفع انشعاب
Candidate165 با دو بسته موازی در گردش بود: Candidate165-OOXML (اعتبارسنجی ساختاری DOCX/XLSX) و Candidate165-PDF-R2 (وابستگی‌های shaping فارسی و fail-closed پیش از persist). Candidate166 هر دو تغییر را روی درخت کد Candidate165-PDF-R2 اعمال می‌کند و سابقه دو بسته قبلی را حفظ می‌کند. این ادغام به‌معنای ادعای هویت بایت‌به‌بایت با یکی از Candidate165ها نیست.

## کنترل‌های ترکیب‌شده
- PDF فارسی: `arabic-reshaper` و `python-bidi` جداگانه بارگذاری می‌شوند؛ نبود هر وابستگی با خطای نوع‌دار و HTTP 503 مشخص می‌شود و قبل از write intent، persist یا audit event اتفاق می‌افتد.
- DOCX/XLSX: فایل به‌عنوان OOXML واقعی بررسی می‌شود؛ `[Content_Types].xml`، رابطه اصلی داخلی `officeDocument` و root XML مستند اصلی کنترل می‌شوند.
- ورودی‌های duplicate/case-duplicate، absolute/traversal/backslash، encrypted، symlink، DTD/ENTITY، VBA، ActiveX، OLE، customUI و ZIPهای غیرعادی/بیش‌ازحد فشرده رد می‌شوند.
- کنترل ساختاری مشترک در `_detect_media_type` قرار دارد و مسیرهای single upload، batch upload و archive import پیش از write intent/ذخیره از آن استفاده می‌کنند. batch باید تمام ورودی‌ها را قبل از اولین persist اعتبارسنجی کند.
- این کنترل anti-malware نیست؛ ClamAV/quarantine و UAT با corpus واقعی Office همچنان لازم‌اند.

## شواهد آزمون Candidate166
- اجرای ترکیبی ۹ ماژول مرتبط: **118 passed، 3 skipped، 2 warnings** در 22.49 ثانیه؛ warningها مربوط به ساخت fixtureهای ZIP با نام تکراری‌اند و در آزمون‌های رد ورودی تکراری ایجاد می‌شوند.
- تفکیک گروه‌ها: `tests/test_documents.py` **43 passed**؛ `test_document_generation.py + test_pdf_generation.py` **19 passed، 3 skipped**؛ `test_document_write_intents.py + test_imports.py` **21 passed**؛ traceability/standards/release-manifest **26 passed**؛ migration policy **9 passed**.
- `pytest --collect-only`: **465 tests collected in 0.81s**. اجرای Full pytest یکپارچه جداگانه timeout شد و در حدود 15% متوقف شد؛ هیچ PASS کلی برای Full pytest ادعا نمی‌شود.
- Requirement validator: PASS، 37 framework sections، 18 requirements، 16 UAT، 27 candidate/PR records، 16 exact CI evidences. Standards validator: PASS، 36 standards، 21 controls، 10 open decisions، 9 gates. `compileall`، JSON/YAML parse و `release_manifest verify` روی 278 فایل: PASS.
- PDF RTL واقعی در محیط فعلی به‌دلیل سه آزمون وابسته به کتابخانه/fixture واقعی Skip مانده است. PostgreSQL16، Docker، Browser E2E، OCR واقعی حقوقی/فارسی، Windows Portable/installer و UAT واقعی Office روی Candidate166 اجرا نشده‌اند.
- هیچ CI exact-head در GitHub برای Candidate166 وجود ندارد؛ نتایج بالا فقط محلی‌اند.

`GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED` تا تصویب WBS وزن‌دار و baseline.

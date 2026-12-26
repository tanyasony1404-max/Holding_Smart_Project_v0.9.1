# Candidate149 — نشست قابل‌ابطال برای سرویس OCR — 2026-12-26

## هدف و سابقه
Candidate149 سخت‌سازی هویت سرویس OCR را روی شاخه مستقل ادامه می‌دهد و Candidate148 را تغییر نمی‌دهد. در Candidate148، worker نقش اختصاصی، حساب فعال و ایمیل ممیزی canonical داشت، اما CLI شناسه کاربر را از متغیر محیطی می‌پذیرفت. شناسه کاربر به‌تنهایی اثبات احراز هویت یا امکان ابطال نشست نبود.

## تغییر امنیتی
- CLI فقط با متغیر محرمانه HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN نشست Bearer را دریافت و با authenticate_token اعتبارسنجی اولیه می‌کند.
- HOLDING_SMART_DOCUMENT_WORKER_USER_ID دیگر credential نیست و نمی‌تواند به‌تنهایی worker را احراز هویت کند.
- HOLDING_SMART_DOCUMENT_WORKER_EMAIL برای انتساب ممیزی استفاده نمی‌شود؛ ایمیل از حساب فعال پایگاه داده استخراج می‌شود.
- تابع canonical_document_ocr_worker_actor علاوه بر نقش انحصاری، token_hash نشست را در هر بار فراخوانی دوباره اعتبارسنجی می‌کند.
- در PostgreSQL بررسی نشست از تابع محدود SECURITY DEFINER یعنی holding_private.resolve_active_session انجام می‌شود؛ در SQLite نشست فعال، زمان انقضا، وضعیت لغو و فعال‌بودن حساب مستقیماً بررسی می‌شود.
- user_id داخل actor باید با user_id نشست معتبر منطبق باشد؛ نشست مفقود، بدشکل، منقضی، لغوشده یا متعلق به حساب غیرفعال با HTTP 401 رد می‌شود.
- پس از اثبات نشست، نقش‌های همان شرکت باید دقیقاً {document_ocr_worker} باشند؛ specialist، نقش انسانی و نقش ترکیبی همچنان رد می‌شوند.
- این اعتبارسنجی در مسیر claim، تمدید lease، خواندن سند منبع پین‌شده، تکمیل و شکست job فراخوانی می‌شود؛ در نتیجه نشست لغوشده نمی‌تواند lease را تمدید یا نتیجه را ثبت کند.

## تنظیم و اجرای Worker
1. برای هر محدوده مجاز OCR، حساب سرویس مجزا ایجاد کنید؛ تنها نقش آن در شرکت هدف باید document_ocr_worker باشد.
2. با همان حساب از endpoint ورود /api/auth/login نشست Bearer بگیرید. درخواست احراز هویت در استقرار سازمانی فقط از مسیر TLS انجام شود.
3. access_token را در secret manager یا سازوکار امن محیط اجرای worker قرار دهید؛ آن را در Git، گزارش، command history، فایل تنظیمات عمومی یا خروجی ترمینال ثبت نکنید.
4. شناسه شرکت و نشست را تنظیم کنید:

```powershell
$env:HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID = 'holding'
$env:HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN = '<access_token از ورود سرویس>'
$env:HOLDING_SMART_DOCUMENT_WORKER_ID = 'ocr-worker-01'
python -m scripts.run_document_ocr_worker --once
```

برای polling:

```powershell
python -m scripts.run_document_ocr_worker --poll-seconds 5
```

نشست فعلی سامانه ۱۲ ساعت عمر دارد. با logout یا logout-all نشست فوراً لغو می‌شود و عملیات بعدی worker آن را نمی‌پذیرد. برای worker پیوسته، چرخش امن نشست و راه‌اندازی مجدد کنترل‌شده پیش از انقضا باید در supervisor/runbook سازمان تعریف شود؛ Candidate149 فعلاً refresh خودکار credential را ادعا نمی‌کند.

## آزمون‌ها و شواهد قطعی CI
- اجرای هدفمند محلی سه فایل OCR: ۱۷ passed و ۲ skipped؛ compileall موفق. Full local pytest در محیط فعلی به علت نبود ماژول psycopg هنگام collection قابل تأیید نبود؛ نتیجه کامل محلی ادعا نمی‌شود.
- اجرای دقیق کد/آزمون Candidate149: [CI #1740](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51992173343)، commit `aeecbe14b842c08b56429ff97d6308782aa14789)، پنج job از پنج job SUCCESS.
- اجرای آخرین HEAD شامل README اصلاح‌شده Portable: [CI #1746](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51993187299)، commit `b38d3cef63d3f7578db6e6fc8b7b1105d4df786b)، پنج job از پنج job SUCCESS: Linux test، PostgreSQL 16 integration، authenticated browser E2E، OCR engine smoke و Windows smoke.
- در Linux و Windows هرکدام ۳۸۸ passed، ۶۵ skipped و ۲ warnings ثبت شد. skippedها PASS نیستند و warnings حذف یا پنهان نشده‌اند.
- Docker build و PostgreSQL Compose runtime smoke، آزمون‌های tenant/RLS/migrations، چرخه قرارداد در Chromium و OCR واقعی تصویر/PDF با Tesseract و Poppler و زبان‌های فارسی/انگلیسی موفق شدند.
- Windows: SQLite test، launcher و API health، ساخت EXE مستقل، smoke خارج از checkout و guided installer موفق. وقتی پورت 8000 اشغال بود EXE پورت 64487 را انتخاب کرد. صحت SHA-256 تعداد 1513 فایل Portable برابر 1513/1513 بود.
- PyInstaller یک warning غیرمسدودکننده درباره hidden import اختیاری `psycopg_binary._uuid` گزارش کرد؛ اجرای EXE و smoke مستقل موفق بود.

## Artifactهای exact-head CI #1746
| Artifact | ID | اندازه ZIP بیرونی | SHA-256 بیرونی |
| --- | ---: | ---: | --- |
| Source bundle | 17929343101 | 877,605 bytes | `630ae71e2d3e3bf60a6b20a993ab6362c1aa0dc01af8641e722522a5fb61253c` |
| Source manifest | 17929378056 | 13,463 bytes | `a5bbbfea52f6ef3c95d197a600f90cfb6c83ed2ec7987e4272f5feeea7394f8c` |
| Windows Portable | 17929583887 | 44,529,528 bytes | `38a3fb4336ad6fc57cb379c76de0487f996c9017599fca45e394ca76484c185f` |

- Source ZIP داخلی: 904,346 bytes؛ SHA-256 `75102e6a3b4ee299170c447e9cffe1e471314d2cd3457a5bbf664ad75ad9ef72`؛ manifest با 260 ردیف، 260/260 hash match و missing=0/mismatch=0. فایل manifest نیز در ZIP به‌صورت جداگانه قرار دارد.
- Manifest artifact داخلی: 27,917 bytes؛ SHA-256 `a41de7424b797394acb6b920574c7a406c2bebef32a0c80d29d2c4edc575ed51`.
- Windows Portable ZIP داخلی: 44,789,256 bytes؛ SHA-256 `16b1957ce7068062441a9fbddf62f9c34e146eaf6506152dfca48538191df18b`؛ CRC سالم، EXE موجود، README با Candidate149 هم‌خوان و 1513/1513 فایل checksum-valid.
- هر سه artifact از همان CI #1746 و HEAD دقیق `b38d3cef63d3f7578db6e6fc8b7b1105d4df786b` هستند؛ artifactهای GitHub در 2027-01-25 منقضی می‌شوند.

## محدودیت‌ها و gateهای باز
این تغییر جایگزین secret manager، TLS، MFA/SSO، محدودسازی دسترسی سیستم‌عامل، ارزیابی نفوذ مستقل یا ممیزی عملیاتی نیست. توکن Bearer همچنان credential حساس است و دسترسی خواندن environment/process باید محدود شود. پایان موفق CI، UAT حقوقی فارسی، دقت OCR، بازیابی بحران، آزمون بار بیش از ۲۰ شرکت و ۵۰۰+ کاربر یا آمادگی Production را ثابت نمی‌کند.

Candidate149 روی شاخه feature/candidate-149-revocable-ocr-worker-session-2026-12-26 نگهداری می‌شود. هیچ تغییری در main یا merge خودکار انجام نشده است. GO-LIVE = NO-GO تا تکمیل gateهای سازمانی.

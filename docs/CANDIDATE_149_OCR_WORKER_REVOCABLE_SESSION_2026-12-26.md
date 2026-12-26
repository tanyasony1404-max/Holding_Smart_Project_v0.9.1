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

## آزمون‌ها
- آزمون CLI: دریافت token، نادیده‌گرفتن user ID/email محیطی، رد user ID بدون نشست و رد token نامعتبر/لغوشده.
- آزمون SQLite: نقش اختصاصی، session-authenticated actor، رد actor ساختگی بدون token_hash، رد حساب غیرفعال، ابطال نشست با logout و رد نشست منقضی.
- آزمون PostgreSQL: ورود واقعی، بررسی actor canonical، رد نقش ترکیبی و مشاهده ابطال نشست پس از logout.
- اجرای محلی هدفمند در محیط توسعه: ۱۷ passed و ۲ skipped (آزمون‌های مخصوص PostgreSQL به‌دلیل نبود DATABASE_URL/درایور PostgreSQL در محیط اجرا). این نتیجه، آزمون CI PostgreSQL نیست.
- اجرای CI دقیق Candidate149 پس از ثبت این سند هنوز در انتظار نتیجه است؛ تا دریافت نتیجه، PASS کامل یا تأیید PostgreSQL اعلام نمی‌شود.

## محدودیت‌ها و gateهای باز
این تغییر جایگزین secret manager، TLS، MFA/SSO، محدودسازی دسترسی سیستم‌عامل، ارزیابی نفوذ مستقل یا ممیزی عملیاتی نیست. توکن Bearer همچنان credential حساس است و دسترسی خواندن environment/process باید محدود شود. پایان موفق CI، UAT حقوقی فارسی، دقت OCR، بازیابی بحران، آزمون بار بیش از ۲۰ شرکت و ۵۰۰+ کاربر یا آمادگی Production را ثابت نمی‌کند.

Candidate149 روی شاخه feature/candidate-149-revocable-ocr-worker-session-2026-12-26 نگهداری می‌شود. هیچ تغییری در main یا merge خودکار انجام نشده است. GO-LIVE = NO-GO تا تکمیل gateهای سازمانی.

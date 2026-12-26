# راهنمای نصب و اجرای Candidate148

## دامنه این بسته
بسته سورس Candidate148 شامل کد، آزمون‌ها، migrationهای 046 و 047، راهنمای فنی و Manifest است. فایل اجرایی Windows در artifact جداگانه holding-smart-windows-portable از CI دقیق Candidate148 ساخته شده است؛ این Portable برای تست تک‌دستگاهی است و نصب‌کننده Production یا سرویس Windows محسوب نمی‌شود.

## پیش‌نیازهای Windows
- Windows 10/11
- Python 3.11 و Python Launcher (`py`)
- PowerShell
- اتصال اینترنت برای نصب dependencyهای Python

## اجرای آزمایشی محلی با SQLite
1. ZIP را در یک مسیر محلی قابل‌نوشتن استخراج کنید.
2. PowerShell را در ریشه پوشه استخراج‌شده باز کنید.
3. این فرمان‌ها را اجرا کنید:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\run_windows.ps1
```

اسکریپت محیط مجازی `.venv` می‌سازد، dependencyهای توسعه را نصب می‌کند و برنامه را با `--port 0` اجرا می‌کند تا سیستم‌عامل یک پورت آزاد انتخاب کند. نشانی داشبورد و API docs در ترمینال چاپ می‌شود. در نبود `DATABASE_URL`، پایگاه SQLite توسعه در `holding_smart_dev.sqlite3` ساخته می‌شود.

برای اجرای آزمون‌های هدفمند Candidate148:

```powershell
.\scripts\run_candidate148_local_tests.ps1
```

این اسکریپت گروه‌های آزمون را در فرایندهای مجزا اجرا می‌کند تا مشکل پایان فرایند pytest در اجرای ترکیبی، نتیجه گروه‌های مستقل را مخدوش نکند.

## اجرای Windows Portable ساخته‌شده از CI Candidate148\n\nArtifact مربوط به run دقیق [#51836607941](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51836607941)، با نام holding-smart-windows-portable و شناسه 17868885162، شامل `HoldingSmart.exe` و اسکریپت‌های راه‌اندازی است. ZIP را از بخش Artifacts همان اجرای GitHub Actions دریافت و در مسیری قابل‌نوشتن استخراج کنید. سپس PowerShell را در ریشه پوشه باز کرده و فرمان‌های زیر را اجرا کنید:\n\n```powershell\n.\\Provision-First-User.ps1\n.\\Start-HoldingSmart.ps1\n```\n\nفرمان اول حساب مدیر را با دریافت تعاملی گذرواژه provision می‌کند؛ فرمان دوم برنامه را روی loopback اجرا کرده و در صورت اشغال بودن پورت 8000 یک پورت آزاد انتخاب می‌کند. در CI دقیق Candidate148، Portable EXE هنگام اشغال پورت 8000 روی پورت 58052 اجرا و health، داشبورد و API بررسی شدند. بسته به‌صورت تک‌دستگاهی و SQLite است؛ برای داده محرمانه یا استقرار چندشرکتی production استفاده نشود.\n\n## فعال‌کردن ورود در حالت SQLite محلی
پیش از اجرای سرور، مدیر اولیه را در پایگاه محلی بسازید:

```powershell
$env:HOLDING_SMART_DB = Join-Path $PWD 'holding_smart_dev.sqlite3'
py -3.11 -m scripts.manage_users --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
$env:HOLDING_SMART_AUTH_REQUIRED = 'true'
.\scripts\run_windows.ps1
```

گذرواژه به‌صورت تعاملی دریافت می‌شود و در history فرمان قرار نمی‌گیرد. آدرس نمونه و شناسه شرکت را برای محیط واقعی مطابق تنظیم سازمان تغییر دهید.

## اجرای PostgreSQL 16 با Docker Compose
برای آزمایش چندنقشی و migrationها:

```powershell
Copy-Item .env.example .env
```

در `.env` گذرواژه‌های مستقل و قوی را برای نقش‌های مدیر پایگاه، برنامه، migrator و provisioner و نیز راز HMAC تنظیم کنید. از مقادیر نمونه استفاده نکنید. سپس:

```powershell
docker compose up --build -d
docker compose ps
```

پس از بالا آمدن سرویس‌ها، اولین مدیر از طریق provisioner جدا ساخته می‌شود:

```powershell
docker compose run --rm account-provisioner --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
```

این دستور در محیط Compose از اعتبارنامه provisioner مستقل استفاده می‌کند. دستورهای مدیریتی را با حساب مدیر پایگاه یا حساب API اجرا نکنید.

## ایجاد هویت اختصاصی OCR
در هر شرکت برای سرویس OCR یک حساب مجزا بسازید؛ حساب انسانی مدیر یا specialist را به worker ندهید:

```powershell
docker compose run --rm account-provisioner --email ocr-worker@example.com --full-name "OCR Worker" --company-id holding --role document_ocr_worker
```

شناسه عددی حساب را از خروجی provisioning بردارید. مقدارهای محیطی زیر را فقط در محیط امن worker تنظیم کنید:

```powershell
$env:HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID = 'holding'
$env:HOLDING_SMART_DOCUMENT_WORKER_USER_ID = '123'
$env:HOLDING_SMART_DOCUMENT_WORKER_ID = 'ocr-worker-01'
python -m scripts.run_document_ocr_worker --once
```

برای polling پیوسته:

```powershell
python -m scripts.run_document_ocr_worker --poll-seconds 5
```

ایمیل worker از متغیر محیطی گرفته نمی‌شود؛ انتساب رخداد ممیزی باید از حساب فعال canonical در پایگاه داده استخراج شود. عضویت worker باید دقیقاً و فقط `document_ocr_worker` باشد. حساب غیرفعال، specialist یا حساب دارای نقش ترکیبی رد می‌شود.

برای OCR واقعی باید Tesseract با زبان‌های موردنیاز (برای نمونه `fas` و `eng`) و در صورت PDF، ابزارهای Poppler (`pdfinfo` و `pdftoppm`) روی ماشین worker نصب و مسیر آن‌ها در PATH یا تنظیمات worker قرار گیرد. بسته سورس این ابزارهای سیستم‌عامل یا traineddata را همراه ندارد.

## ترتیب migration و احتیاط
در نصب تازه، ترتیب انتهایی migrationها `043 → 044 → 045 → 046 → 047` است. migrationهای اعمال‌شده را تغییر، حذف یا شماره‌گذاری مجدد نکنید. اگر در پایگاه موجود migration 045 بدون 044 ثبت شده است، migration 044 را به‌صورت backfill اجرا نکنید؛ ابتدا `schema_migrations` را بررسی و فقط پس از بازبینی، migration جدید forward-only طراحی کنید.

## محدودیت و هشدار استقرار
- Candidate148 هنوز CI دقیق روی Commit خودش، آزمون زنده PostgreSQL 16، آزمون Windows روی نسخه جدید و آزمون UAT ندارد.
- بسته Windows Portable قبلی مربوط به Candidate145.3 است و Candidate148 را شامل نمی‌شود.
- اجرای SQLite برای توسعه/تست تک‌ماشین است؛ آن را مبنای بهره‌برداری چندشرکتی و بیش از ۵۰۰ کاربر قرار ندهید.
- قبل از Go-Live به ارزیابی امنیت مستقل، SSO/MFA، مدیریت کلید/KMS، SBOM و امضای انتشار، اسکن بدافزار، ممیزی تغییرناپذیر و خارج از میزبان، بازیابی بحران، آزمون بار و پذیرش سازمانی نیاز است.

# راهنمای نصب و اجرای Candidate148

## دامنه بسته‌ها
دو خروجی از یک خط کد وجود دارد:
- Source bundle برای اجرای توسعه، PostgreSQL، migrationها و worker پردازش OCR.
- Windows Portable برای نمایش و ارزیابی تک‌دستگاهی با SQLite و loopback؛ این بسته، نصب‌کننده Production یا Windows Service نیست.

Artifactهای Candidate148 از اجرای دقیق GitHub Actions #51986280539 هستند:
- Source bundle: artifact ID 17927251908.
- Source manifest: artifact ID 17927246885.
- Windows Portable: artifact ID 17927516203.
از Source و Portable یک اجرای واحد استفاده کنید و فایل‌های اجرای متفاوت را با هم ترکیب نکنید. نسخه مرجع پایدارتر برای دریافت، ZIP ترکیبی rev2 ذخیره‌شده در پوشه 05_Final_Handover در Dropbox است.

## اجرای سریع Windows Portable
پیش‌نیاز: Windows 10/11 و PowerShell. Portable مستقل از Python سیستم ساخته شده است.
1. ZIP کامل را در پوشه‌ای قابل‌نوشتن استخراج کنید؛ فایل EXE را مستقیماً از داخل ZIP اجرا نکنید.
2. PowerShell را در ریشه پوشه استخراج‌شده باز کنید.
3. حساب مدیر محلی اولیه را ایجاد کنید:
    .\Provision-First-User.ps1
   گذرواژه در prompt تعاملی دریافت می‌شود؛ آن را در اسکریپت یا فرمان command history قرار ندهید.
4. برنامه را اجرا کنید:
    .\Start-HoldingSmart.ps1
5. نشانی Dashboard و API docs در ترمینال چاپ می‌شود. پنجره PowerShell را باز نگه دارید؛ برای توقف برنامه Ctrl+C بزنید.
6. اگر پورت پیش‌فرض 8000 اشغال باشد، launcher یک پورت آزاد انتخاب می‌کند.

داده محلی، فایل اسناد و secretهای نصب در %LOCALAPPDATA%\HoldingSmart\ نگهداری می‌شوند. پیش از پشتیبان‌گیری برنامه را متوقف کنید و هر دو secret را همراه داده پشتیبان حفظ کنید؛ از قرار دادن secret در Git، ایمیل یا پوشه اشتراکی خودداری کنید.

## مرز و محدودیت Windows Portable
- یک پایگاه SQLite و اتصال loopback برای تست تک‌دستگاهی.
- Windows Service، TLS، SSO/MFA، PostgreSQL چندشرکتی، مدیریت کلید سازمانی یا استقرار HA را provision نمی‌کند.
- Tesseract، Poppler، داده زبانی فارسی/انگلیسی و OCR worker جداگانه را bundle نمی‌کند.
- از آن برای اطلاعات محرمانه یا بهره‌برداری عملیاتی بیش از یک کاربر/شرکت استفاده نکنید.

## اجرای سورس برای توسعه و تست SQLite
پیش‌نیازها: Windows 10/11، Python 3.11، Python Launcher (py)، PowerShell و اینترنت برای نصب dependencyها.
1. Source ZIP را استخراج کنید.
2. PowerShell را در ریشه سورس باز کنید.
3. اجرا کنید:
    Set-ExecutionPolicy -Scope Process Bypass
    .\scripts\run_windows.ps1
اسکریپت محیط مجازی و dependencyهای توسعه را آماده و سرور را با پورت صفر اجرا می‌کند تا سیستم‌عامل پورت آزاد اختصاص دهد. اگر DATABASE_URL تعریف نشده باشد، SQLite توسعه ساخته می‌شود.
4. آزمون‌های هدفمند Candidate148 را اجرا کنید:
    .\scripts\run_candidate148_local_tests.ps1
این اسکریپت گروه‌های آزمون را در فرایندهای مجزا اجرا می‌کند.

## اجرای PostgreSQL 16 با Docker Compose
برای تست چندنقشی و migrationها از Source bundle استفاده کنید. در ریشه سورس:
    Copy-Item .env.example .env
مقادیر نمونه را با گذرواژه‌های مستقل و قوی برای نقش مدیر پایگاه، برنامه، migrator و provisioner و نیز راز HMAC جایگزین کنید. سپس:
    docker compose up --build -d
    docker compose ps
حساب مدیر اولیه را با provisioner جدا بسازید:
    docker compose run --rm account-provisioner --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
از اعتبارنامه مدیر پایگاه یا حساب API برای عملیات provisioning استفاده نکنید.

## ایجاد هویت اختصاصی OCR
برای هر شرکت حساب مستقل بسازید؛ حساب انسانی مدیر یا specialist را به worker تبدیل نکنید:

    docker compose run --rm account-provisioner --email ocr-worker@example.com --full-name "OCR Worker" --company-id holding --role document_ocr_worker

حساب باید فعال و مجموعه نقش‌های آن در شرکت هدف دقیقاً {document_ocr_worker} باشد. حساب انسانی یا دارای نقش اضافی رد می‌شود.

برای worker احراز هویت اجباری، شناسه عددی کاربر به‌تنهایی credential نیست. ابتدا با حساب سرویس از endpoint ورود نشست Bearer دریافت کنید. در PowerShell:

    $credential = Get-Credential -Message "OCR service account"
    $password = [System.Net.NetworkCredential]::new("", $credential.Password).Password
    $body = @{ email = $credential.UserName; password = $password } | ConvertTo-Json
    $session = Invoke-RestMethod -Method Post -Uri "https://<server>/api/auth/login" -ContentType "application/json" -Body $body
    $env:HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID = 'holding'
    $env:HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN = $session.access_token
    $env:HOLDING_SMART_DOCUMENT_WORKER_ID = 'ocr-worker-01'
    Remove-Variable password,body,credential

در محیط واقعی، endpoint ورود فقط از مسیر TLS فراخوانی شود. access_token را فقط در secret manager یا مخزن secrets مدیر سرویس قرار دهید؛ آن را در Git، log، history فرمان یا فایل تنظیمات عمومی ننویسید. ایمیل audit از حساب فعال پایگاه داده استخراج می‌شود و environment email نادیده گرفته می‌شود.

برای اجرای یک job:

    python -m scripts.run_document_ocr_worker --once

برای polling پیوسته:

    python -m scripts.run_document_ocr_worker --poll-seconds 5

نشست فعلی ۱۲ ساعت عمر دارد. هر عملیات worker اعتبار نشست را مجدداً از پایگاه داده می‌سنجد؛ logout/logout-all، انقضا یا غیرفعال‌کردن حساب، عملیات بعدی را رد می‌کند. پس از انقضا نشست جدید بگیرید و worker را با secret به‌روز راه‌اندازی کنید. refresh خودکار نشست در این نسخه پیاده نشده است.

برای OCR واقعی، Tesseract با زبان‌های موردنیاز (مانند fas و eng) و برای PDF ابزارهای Poppler (pdfinfo و pdftoppm) را روی میزبان worker نصب کنید. این اجزای سیستم‌عامل همراه Portable نیستند.

## ترتیب migration و پایگاه‌های موجود
در سورس Candidate161، ترتیب migrationهای انتهایی 043 → 044 → 045 → 046 → 047 → 048 است. migration 048 گیت هویت بازبین امضای قرارداد را به نشست PostgreSQL متصل می‌کند. migration اعمال‌شده را تغییر، حذف یا شماره‌گذاری مجدد نکنید. اگر در پایگاه موجود migration 045 بدون 044 ثبت شده است، migration 044 را backfill نکنید؛ ابتدا schema_migrations و وضعیت واقعی همان پایگاه را بررسی کنید و در صورت نیاز فقط migration جدید forward-only و بازبینی‌شده بسازید. همچنین چون فایل دقیق Candidate159 rev2 که در Paper به 048 اشاره داشت بازیابی نشد، قبل از هر upgrade واقعی، checksum ثبت‌شده migration 048 در schema_migrations باید با فایل موجود مقایسه شود؛ روی mismatch اجرا متوقف بماند و DBA ابتدا ترتیب/تاریخچه را reconcile کند.

## شواهد آزمون و هشدارهای شناخته‌شده
CI دقیق Candidate148 در پنج job موفق شده است؛ Linux و Windows هرکدام 385 passed، 65 skipped و 2 warnings داشته‌اند. skippedها PASS نیستند و warningها باید بررسی شوند. PostgreSQL 16 integration، authenticated browser E2E، OCR image/PDF smoke و Windows Portable external smoke نیز موفق بوده‌اند. جزئیات و SHA-256ها در docs/CANDIDATE_148_TEST_EVIDENCE_FA.md ثبت شده‌اند.
این CI معادل نصب روی سیستم شما یا UAT دستی سازمان نیست. قبل از Go-Live به بازبینی امنیت مستقل، SSO/MFA، KMS، SBOM/provenance/signing، malware scan/quarantine، ممیزی WORM/off-host، backup/restore/DR، مانیتورینگ و آزمون load/soak و پذیرش سازمانی نیاز است.

GO-LIVE = NO-GO تا زمان تکمیل و امضای gateهای فوق.
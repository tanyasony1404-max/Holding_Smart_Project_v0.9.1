# Holding Smart Project v0.9.1

سامانه یکپارچه قراردادها و امور بازرگانی هلدینگ

> این مخزن نسخه توسعه‌پذیر و قابل اجرای اولیه است؛ هنوز تحویل نهایی سازمانی یا آماده پردازش اطلاعات محرمانه نیست.

## قابلیت‌های پیاده‌سازی‌شده

### قراردادها
- ثبت و فهرست قراردادها با شماره یکتا در محدوده شرکت
- الگوهای رسمی/غیررسمی و ایجاد قرارداد از الگو
- ثبت نسخه‌ها و تاریخچه نسخه
- گردش تأیید مرحله‌ای حقوقی، مالی و مدیر ارشد
- الزام ایجاد نسخه جدید پس از رد قرارداد
- جلوگیری از بایگانی بدون تأیید نسخه جاری و قفل نسخه پس از بایگانی

### امور بازرگانی
- ثبت و فهرست تأمین‌کنندگان
- ایجاد استعلام و دعوت تأمین‌کنندگان
- ثبت و مقایسه پیشنهادها
- ایجاد و صدور سفارش خرید از پیشنهاد
- ثبت رسید جزئی/کامل با کنترل مبلغ تجمعی در برابر سفارش
- ثبت مرجوعی بر اساس رسید با کنترل مانده قابل مرجوعی
- دفتر سفارش‌های خرید با مبلغ سفارش، دریافت‌شده، مرجوعی و مانده دریافت

### رابط کاربری
- داشبورد فارسی راست‌چین و واکنش‌گرا
- صفحات قرارداد، الگو، تأمین‌کننده، استعلام، سفارش خرید، رسید و مرجوعی
- ورود و خروج از داشبورد در حالت احراز هویت اجباری

### احراز هویت و مجوزها
- هش گذرواژه با PBKDF2-HMAC-SHA256 و salt تصادفی
- نشست Bearer تصادفی با عمر ۱۲ ساعت؛ فقط hash توکن در پایگاه داده ذخیره می‌شود
- قابلیت ابطال نشست با خروج
- عضویت کاربر در شرکت و نقش‌های `user`، `specialist`، `manager` و `senior_manager`
- کنترل شرکت و حداقل نقش در مسیرهای قرارداد و بازرگانی
- در حالت احراز هویت اجباری، هویت ایجادکننده/تأییدکننده از نشست معتبر سرور گرفته می‌شود

## پیش‌نیازها
- Python 3.11 یا بالاتر
- Git
- برای اجرا در کانتینر: Docker Desktop و Docker Compose

## اجرا در Windows

PowerShell را در ریشه مخزن باز کنید:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\scripts\\run_windows.ps1
```

یا نصب دستی:

```powershell
py -3.11 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

نشانی‌های محلی:
- داشبورد: http://127.0.0.1:8000/
- مستندات API: http://127.0.0.1:8000/docs
- سلامت سرویس: http://127.0.0.1:8000/health

## ساخت اولین حساب کاربری

ابتدا همان مسیر پایگاه داده برنامه را تنظیم و کاربر مدیر اولیه را ایجاد کنید. گذرواژه در زمان اجرا به‌صورت تعاملی دریافت می‌شود و در history فرمان قرار نمی‌گیرد:

```powershell
$env:HOLDING_SMART_DB = (Join-Path (Get-Location) "holding_smart_dev.sqlite3")
python -m scripts.manage_users --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
```

برای آزمودن کنترل دسترسی در محیط محلی، احراز هویت اجباری را روشن کنید و سپس برنامه را اجرا کنید:

```powershell
$env:HOLDING_SMART_AUTH_REQUIRED = "true"
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

صفحه ورود داشبورد فعال می‌شود. APIهای احراز هویت:
- `POST /api/auth/login`
- `GET /api/auth/me`
- `POST /api/auth/logout`

نقش‌ها:
- `user`: مشاهده اطلاعات شرکت
- `specialist`: ایجاد و ویرایش عملیات قرارداد/بازرگانی، ارسال قرارداد و ثبت رسید/مرجوعی
- `manager`: مجوزهای specialist به‌علاوه صدور سفارش و تأییدهای حقوقی/مالی
- `senior_manager`: مجوزهای manager به‌علاوه تأیید مرحله مدیر ارشد

برای الزام ورود در تنظیمات استقرار، `HOLDING_SMART_ENV=production` نیز احراز هویت را اجباری می‌کند. **این تنظیم به‌تنهایی برنامه را به محصول آماده تولید تبدیل نمی‌کند.**

## اجرای محلی با Docker

```powershell
Copy-Item .env.example .env
docker compose up --build -d
```

داشبورد روی http://127.0.0.1:8000/ اجرا می‌شود. برای ساخت کاربر در همان volume پایدار:

```powershell
docker compose exec holding-smart python -m scripts.manage_users --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
```

برای فعال‌کردن ورود اجباری در کانتینر، مقدار `HOLDING_SMART_AUTH_REQUIRED=true` را در فایل محلی `.env` قرار دهید و سرویس را بازسازی/راه‌اندازی کنید:

```powershell
docker compose up -d
```

فایل `.env` در Git مستثناست. هیچ گذرواژه یا کلید محرمانه‌ای را در مخزن ثبت نکنید.

## پایگاه داده توسعه

به‌صورت پیش‌فرض SQLite در `holding_smart_dev.sqlite3` ساخته می‌شود. مسیر با متغیر `HOLDING_SMART_DB` قابل تنظیم است. Docker از volume پایدار `holding_smart_data` استفاده می‌کند. SQLite فقط برای توسعه، نمایش و آزمون اولیه است.

## پشتیبان‌گیری و بازیابی SQLite

در Windows و با همان مقدار `HOLDING_SMART_DB`:

```powershell
python -m scripts.db_maintenance check
python -m scripts.db_maintenance backup
python -m scripts.db_maintenance restore .\\backups\\holding_smart_YYYYMMDDTHHMMSSZ.sqlite3
```

پیش از بازیابی، برنامه را متوقف کنید. فایل مقصد فعلی با پسوند `.pre-restore-<UTC>.bak` و از طریق SQLite backup API نگهداری می‌شود؛ سپس نسخه پشتیبان بررسی‌شده جایگزین می‌شود. نام فایل backup را با نام واقعی فایل ساخته‌شده جایگزین کنید. این ابزارها جایگزین پشتیبان‌گیری و بازیابی عملیاتی PostgreSQL نیستند.

## آزمون و اعتبارسنجی

```powershell
python -m compileall -q app tests
node --check app/static/app.js
pytest
```

GitHub Actions همین مراحل را اجرا می‌کند. آخرین CI موفق در زمان ثبت این نسخه ۱۷ آزمون خودکار را گذرانده است؛ گزارش دقیق اجرا در بخش Actions مخزن قابل مشاهده است.

## موارد باقی‌مانده پیش از پایلوت سازمانی

- PostgreSQL، Migrationهای نسخه‌بندی‌شده و Row-Level Security؛
- SSO سازمانی، MFA، بازیابی حساب، محدودسازی نرخ ورود و مدیریت نشست توسط مدیر؛
- تفکیک واقعی وظایف حقوقی/مالی/مدیر ارشد و منع خودتأییدی بر اساس سیاست سازمان؛
- دفتر ممیزی append-only و tamper-evident برای همه تغییرات؛
- مدیریت امن پیوست‌ها، اسکن بدافزار، رمزنگاری و مدیریت کلید؛
- تکمیل اقلام سفارش، مقادیر/واحدها، انبار، بازرسی و گردش کامل تحویل؛
- سخت‌سازی TLS/reverse proxy، مدیریت secrets، مانیتورینگ و آزمون نفوذ؛
- آزمون‌های مهاجرت، امنیتی و End-to-End مرورگر در محیط کنترل‌شده.

در نسخه فعلی نقش `manager` می‌تواند هر دو مرحله حقوقی و مالی را تأیید کند؛ تفکیک وظایف سخت‌گیرانه هنوز کامل نشده است. SQLite نیز tenant isolation عملیاتی و RLS فراهم نمی‌کند. بنابراین **از حالت توسعه و پایگاه داده SQLite برای اطلاعات محرمانه یا بهره‌برداری سازمانی استفاده نکنید**.

جزئیات موانع انتشار در `docs/SECURITY_AND_RELEASE_GATES.md` ثبت شده است.

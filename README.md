# Holding Smart Project v0.9.1

سامانه یکپارچه قراردادها و امور بازرگانی هلدینگ

> این مخزن شامل نسخه توسعه‌پذیر و قابل اجرای اولیه است. نسخه حاضر هنوز تأییدیه استقرار عملیاتی یا پردازش اطلاعات محرمانه سازمان را ندارد.

## قابلیت‌های پیاده‌سازی‌شده

### قراردادها
- ثبت و فهرست قراردادها با شماره یکتا در محدوده شرکت
- الگوهای رسمی و شخصی و ایجاد قرارداد از الگو
- ثبت نسخه‌ها و تاریخچه نسخه
- گردش تأیید مرحله‌ای حقوقی، مالی و مدیر ارشد
- الزام ایجاد نسخه جدید پس از رد قرارداد
- جلوگیری از بایگانی بدون تأیید نسخه جاری و قفل نسخه پس از بایگانی
- جلوگیری از خودتأییدی ایجادکننده و الزام حساب‌های مجزا برای مراحل تأیید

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
- ورود/خروج و نمایش رویدادهای ممیزی در حالت احراز هویت اجباری

### احراز هویت، مجوزها و ممیزی
- هش گذرواژه با PBKDF2-HMAC-SHA256 و salt تصادفی
- نشست Bearer تصادفی با عمر ۱۲ ساعت؛ فقط hash توکن در پایگاه داده ذخیره می‌شود
- قابلیت ابطال نشست با خروج
- عضویت کاربر در شرکت و نقش‌های `user`، `specialist`، `manager` و `senior_manager`
- کنترل شرکت و حداقل نقش در مسیرهای قرارداد و بازرگانی
- ثبت رویدادهای اصلی قرارداد/بازرگانی؛ جلوگیری از UPDATE/DELETE عادی در جدول ممیزی
- API و صفحه داشبورد ممیزی برای مدیران شرکت

## معماری و پایگاه داده

دو حالت پایگاه داده پشتیبانی می‌شود:

- **اجرای مستقیم در Windows یا Python:** در نبود متغیر `DATABASE_URL`، برنامه از SQLite توسعه در فایل `holding_smart_dev.sqlite3` استفاده می‌کند.
- **اجرای Docker Compose:** سرویس PostgreSQL 16 اجرا می‌شود و برنامه از طریق `DATABASE_URL` به آن متصل می‌شود. در شروع برنامه، مهاجرت‌های SQL نسخه‌بندی‌شده با قفل advisory و کنترل checksum اجرا می‌شوند.

فایل مهاجرت اولیه در `migrations/versions/001_initial_schema.sql` است. پس از اعمال یک مهاجرت، محتوای همان فایل نباید تغییر کند؛ تغییرهای بعدی باید در فایل مهاجرت جدید ثبت شوند. جدول `schema_migrations` نسخه و SHA-256 هر مهاجرت را نگهداری می‌کند.

**محدودیت مهم:** PostgreSQL adapter و مهاجرت اولیه پیاده‌سازی و در CI با PostgreSQL 16 آزموده شده‌اند؛ اما Row-Level Security (RLS)، آزمون بازیابی تولید، failover، connection pooling عملیاتی، SSO/MFA و سخت‌سازی نهایی زیرساخت هنوز کامل نشده‌اند. تا تکمیل این موارد، استقرار عملیاتی یا ورود اطلاعات محرمانه مجاز نیست.

## پیش‌نیازها

- Python 3.11 یا بالاتر
- Git
- برای PostgreSQL محلی: Docker Desktop و Docker Compose

## اجرا در Windows با SQLite توسعه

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

نشانی‌ها:
- داشبورد: http://127.0.0.1:8000/
- مستندات API: http://127.0.0.1:8000/docs
- سلامت سرویس: http://127.0.0.1:8000/health

این مسیر برای توسعه سریع با SQLite است. برای استفاده از PostgreSQL خارج از Docker، متغیر `DATABASE_URL` را به اتصال یک پایگاه PostgreSQL موجود تنظیم کنید؛ برنامه مهاجرت‌های نسخه‌بندی‌شده را هنگام شروع اجرا خواهد کرد.

## اجرای Docker Compose با PostgreSQL

ابتدا فایل تنظیمات محلی را بسازید:

```powershell
Copy-Item .env.example .env
```

در فایل `.env` مقدار `POSTGRES_PASSWORD` را با گذرواژه تصادفی مختص خود جایگزین کنید. سپس از پوشه ریشه پروژه اجرا کنید:

```powershell
docker compose up --build -d
docker compose ps
```

Compose ابتدا PostgreSQL 16 را health-check می‌کند، سپس برنامه را اجرا می‌کند. مهاجرت پایگاه داده در startup برنامه انجام می‌شود. داشبورد روی http://127.0.0.1:8000/ در دسترس است. پورت PostgreSQL به بیرون منتشر نشده و فقط در شبکه داخلی Compose قابل دسترسی است.

### ایجاد اولین حساب مدیر

پس از بالا آمدن سرویس‌ها، در PowerShell اجرا کنید:

```powershell
docker compose exec holding-smart python -m scripts.manage_users --email admin@example.com --full-name "Holding Admin" --company-id holding --role senior_manager
```

گذرواژه دو بار به‌صورت تعاملی دریافت می‌شود و در history فرمان قرار نمی‌گیرد. سپس با همان ایمیل و گذرواژه وارد داشبورد شوید. در Compose مقدار `HOLDING_SMART_AUTH_REQUIRED` به‌صورت پیش‌فرض فعال است.

برای بررسی وضعیت سرویس‌ها:

```powershell
docker compose ps
docker compose logs --tail 100 holding-smart
docker compose logs --tail 100 postgres
```

فایل `.env` در Git مستثناست. هیچ گذرواژه یا کلید محرمانه‌ای را در مخزن ثبت نکنید.

## API احراز هویت و نقش‌ها

- `POST /api/auth/login`
- `GET /api/auth/me`
- `POST /api/auth/logout`

نقش‌ها:
- `user`: مشاهده اطلاعات شرکت
- `specialist`: عملیات روزمره قرارداد/بازرگانی، ارسال قرارداد، ثبت رسید و مرجوعی
- `manager`: مجوزهای specialist به‌علاوه صدور سفارش و امکان تأیید حقوقی یا مالی
- `senior_manager`: مجوزهای manager به‌علاوه تأیید مرحله مدیر ارشد

در حالت احراز هویت اجباری، ایجادکننده نسخه اجازه تأیید همان نسخه را ندارد و هر مرحله تأیید باید توسط حساب متفاوتی انجام شود. این کنترل اولیه هنوز جایگزین سیاست تفکیک وظایف اختصاصی سازمان یا SSO/MFA نیست. برای الزام ورود، `HOLDING_SMART_ENV=production` نیز bearer authentication را اجباری می‌کند؛ این متغیر به‌تنهایی برنامه را آماده تولید نمی‌کند.

## پشتیبان‌گیری و بازیابی

اسکریپت `scripts/db_maintenance.py` فقط برای SQLite توسعه است:

```powershell
python -m scripts.db_maintenance check
python -m scripts.db_maintenance backup
python -m scripts.db_maintenance restore .\\backups\\holding_smart_YYYYMMDDTHHMMSSZ.sqlite3
```

پیش از بازیابی SQLite برنامه را متوقف کنید. فایل مقصد فعلی پیش از جایگزینی به‌صورت snapshot نگهداری می‌شود.

برای PostgreSQL در Docker، نسخه پشتیبان منطقی را می‌توان با ابزار رسمی `pg_dump` گرفت:

```powershell
New-Item -ItemType Directory -Force .\\backups
docker compose exec -T postgres pg_dump -U holding_smart -d holding_smart -Fc > .\\backups\\holding_smart.dump
```

این فرمان فقط backup می‌سازد. رویه بازیابی PostgreSQL، رمزنگاری/نگهداری خارج از سایت، retention policy و آزمون disaster recovery سازمانی هنوز باید تعریف و اعتبارسنجی شود؛ بازیابی را ابتدا روی یک پایگاه جداگانه تمرین کنید.

## آزمون و اعتبارسنجی

در محیط SQLite توسعه:

```powershell
python -m compileall -q app migrations tests
node --check app/static/app.js
pytest
```

CI علاوه بر این مراحل، Docker image را می‌سازد و یک job مجزا با PostgreSQL 16 برای مهاجرت، ورود، الگوی قرارداد، گردش تأیید، سفارش خرید، رسید، مرجوعی و ممیزی اجرا می‌کند. نتیجه اجرای واقعی را در بخش Actions مخزن مشاهده کنید.

## موارد باقی‌مانده پیش از پایلوت سازمانی

- PostgreSQL RLS با context امن شرکت و آزمون عدم نشت tenant؛
- SSO سازمانی، MFA، بازیابی حساب، محدودسازی نرخ ورود و مدیریت نشست توسط مدیر؛
- تفکیک permission group حقوقی/مالی/مدیر ارشد طبق سیاست سازمان؛
- آرشیو ممیزی مستقل WORM، زنجیره هش/امضای رویداد و retention policy؛
- مدیریت امن پیوست‌ها، اسکن بدافزار، رمزنگاری و مدیریت چرخه کلید؛
- تکمیل اقلام سفارش، مقادیر/واحدها، انبار، بازرسی و گردش کامل تحویل؛
- connection pooling، backup/restore عملیاتی PostgreSQL، failover و مانیتورینگ؛
- سخت‌سازی TLS/reverse proxy، secret management، آزمون نفوذ و End-to-End مرورگر؛
- نصب‌کننده/سرویس Windows و آزمون واقعی روی سیستم مقصد.

PostgreSQL و CI یکپارچه در این نسخه پیاده‌سازی شده‌اند، اما **استقرار تولیدی، RLS و disaster recovery هنوز تأیید نشده‌اند**. SQLite توسعه و Compose محلی را برای اطلاعات محرمانه یا عملیات واقعی سازمان استفاده نکنید.

جزئیات موانع انتشار در `docs/SECURITY_AND_RELEASE_GATES.md` ثبت شده است.

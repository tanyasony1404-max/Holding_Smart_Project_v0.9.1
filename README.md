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
- **اجرای Docker Compose:** سرویس PostgreSQL 16 با سه نقش جدا اجرا می‌شود: مدیر پایگاه فقط برای bootstrap، نقش migrator برای DDL/migrations، و نقش app برای درخواست‌های API. سرویس bootstrap قبل از اجرای برنامه نقش‌ها را می‌سازد، migrationهای checksum-verified را اعمال و کلید HMAC مربوط به tenant RLS را در schema خصوصی ذخیره می‌کند. کانتینر API فقط اعتبارنامه app را دریافت می‌کند و مالک جدول‌ها یا مجوز DDL ندارد.

فایل مهاجرت اولیه در `migrations/versions/001_initial_schema.sql` است. پس از اعمال یک مهاجرت، محتوای همان فایل نباید تغییر کند؛ تغییرهای بعدی باید در فایل مهاجرت جدید ثبت شوند. جدول `schema_migrations` نسخه و SHA-256 هر مهاجرت را نگهداری می‌کند.

PostgreSQL RLS برای جداول اصلی قرارداد، گردش تأیید، تأمین‌کننده، استعلام، پیشنهاد، سفارش، رسید، مرجوعی و ممیزی فعال است. نقش app نه superuser است و نه مالک جداول؛ سیاست‌های RLS به یک زمینه شرکت کوتاه‌عمر و HMAC امضاشده نیاز دارند. کلید امضا در schema خصوصی DB قرار دارد و از طریق نقش app قابل خواندن نیست. CI این رفتار را با PostgreSQL 16 و دو شرکت مستقل بررسی می‌کند. جداول هویت/عضویت/نشست هنوز به سیاست RLS اختصاصی نیاز دارند؛ این موضوع در release gates مشخص شده است.

**محدودیت مهم:** این کنترل‌ها یک لایه جداسازی tenant در پایگاه داده فراهم می‌کنند، اما به‌تنهایی تأییدیه امنیتی یا آمادگی تولید نیستند. بازیابی PostgreSQL، failover، connection pooling عملیاتی، SSO/MFA، آزمون نفوذ و سخت‌سازی زیرساخت هنوز تکمیل و تأیید نشده‌اند.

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

در فایل `.env` چهار مقدار تصادفی و مستقل بسازید: `POSTGRES_ADMIN_PASSWORD`، `POSTGRES_APP_PASSWORD`، `POSTGRES_MIGRATOR_PASSWORD` و `HOLDING_RLS_SECRET`. سه گذرواژه پایگاه باید دست‌کم ۲۴ نویسه و کلید HMAC باید دست‌کم ۶۴ نویسه باشد. برای تولید مقدار تصادفی در PowerShell (هر فرمان را جداگانه برای مقدار مربوطه اجرا و در `.env` جایگزین کنید):

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

سپس از پوشه ریشه پروژه اجرا کنید:

```powershell
docker compose up --build -d
docker compose ps
```

Compose ابتدا PostgreSQL 16 را health-check می‌کند. سرویس `db-bootstrap` با حساب مدیر، نقش‌های `holding_migrator` و `holding_app` را با مجوزهای جدا ایجاد می‌کند؛ migrationها را با نقش migrator اعمال و کلید HMAC را در schema خصوصی seed می‌کند. سپس کانتینر API با نقش `holding_app` اجرا می‌شود. اعتبارنامه مدیر و migrator در کانتینر API قرار نمی‌گیرد و پورت PostgreSQL نیز به میزبان منتشر نشده است. داشبورد روی http://127.0.0.1:8000/ در دسترس است.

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
docker compose exec -T postgres pg_dump -U postgres -d holding_smart -Fc > .\\backups\\holding_smart.dump
```

این فرمان فقط backup می‌سازد. رویه بازیابی PostgreSQL، رمزنگاری/نگهداری خارج از سایت، retention policy و آزمون disaster recovery سازمانی هنوز باید تعریف و اعتبارسنجی شود؛ بازیابی را ابتدا روی یک پایگاه جداگانه تمرین کنید.

## آزمون و اعتبارسنجی

در محیط SQLite توسعه:

```powershell
python -m compileall -q app migrations tests
node --check app/static/app.js
pytest
```

CI علاوه بر این مراحل، Docker image و Compose کامل PostgreSQL را می‌سازد و راه‌اندازی می‌کند، نقش واقعی اتصال API را بررسی می‌کند و یک job مجزا با PostgreSQL 16 برای migration، ورود، RLS امضاشده، الگوی قرارداد، گردش تأیید، سفارش خرید، رسید، مرجوعی و ممیزی اجرا می‌کند. در job اصلی، فایل `MANIFEST.sha256` نیز برای تمام فایل‌های تحویلی تولید و verify می‌شود و به‌صورت artifact قابل دریافت است. نتیجه اجرای واقعی را در بخش Actions مخزن مشاهده کنید.

## موارد باقی‌مانده پیش از پایلوت سازمانی

- آزمون امنیتی مستقل و بازبینی سیاست‌های RLS در برابر سناریوهای SQL injection و privilege escalation؛
- SSO سازمانی، MFA، بازیابی حساب، محدودسازی نرخ ورود و مدیریت نشست توسط مدیر؛
- تفکیک permission group حقوقی/مالی/مدیر ارشد طبق سیاست سازمان؛
- آرشیو ممیزی مستقل WORM، زنجیره هش/امضای رویداد و retention policy؛
- مدیریت امن پیوست‌ها، اسکن بدافزار، رمزنگاری و مدیریت چرخه کلید؛
- تکمیل اقلام سفارش، مقادیر/واحدها، انبار، بازرسی و گردش کامل تحویل؛
- connection pooling، backup/restore عملیاتی PostgreSQL، failover و مانیتورینگ؛
- سخت‌سازی TLS/reverse proxy، secret management، آزمون نفوذ و End-to-End مرورگر؛
- نصب‌کننده/سرویس Windows و آزمون واقعی روی سیستم مقصد.

PostgreSQL، نقش‌های جداگانه migrator/app، RLS مبتنی بر زمینه HMAC امضاشده و آزمون یکپارچه PostgreSQL 16 پیاده‌سازی شده‌اند؛ اما **استقرار تولیدی و disaster recovery هنوز تأیید نشده‌اند**. SQLite توسعه و Compose محلی را برای اطلاعات محرمانه یا عملیات واقعی سازمان استفاده نکنید.

جزئیات موانع انتشار در `docs/SECURITY_AND_RELEASE_GATES.md` ثبت شده است.

## تهیه و بررسی بسته تحویل و هش فایل‌ها

برای ساخت manifest در ریشه پروژه:

```powershell
python -m scripts.release_manifest create
python -m scripts.release_manifest verify
```

این فایل SHA-256 فایل‌های سورس/مستندات را فهرست می‌کند و فایل‌های پیکربندی محرمانه `.env`، کلیدهای خصوصی، فایل‌های دیتابیس محلی و محیط‌های مجازی را حذف می‌کند. گزینه verify تغییر فایل‌ها، فایل مفقود، فایل اضافه و مسیر ناامن را گزارش می‌دهد. CI نسخه verify‌شده را در artifact با نام `holding-smart-source-manifest` به مدت ۳۰ روز نگه می‌دارد. `.env.example` نمونه بدون secret است و در manifest لحاظ می‌شود.

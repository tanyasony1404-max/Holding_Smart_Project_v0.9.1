# Holding Smart Project v0.9.1 — وضعیت مرجع پروژه

تاریخ بازبینی: 2026-12-08

## مرجع کد و وضعیت انتشار

- مخزن: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- شاخه مرجع فعلی: `main`
- آخرین commit سورس برنامه که CI کامل آن را تأیید کرده: `bcd7641df2599b519567812316e9d578a46e7210` (PR #12 پس از آن فقط مستندات را اصلاح کرد و با commit ادغام `6bb99d08db81dae8a15af2100303f99c6e866c7e` روی `main` نشست).
- ادغام PR #11 (زنجیره صحت ممیزی): `cf391a8a8d7ad1b2d4258d5ce41cfb478d77d5e2` — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/11
- CI روی سورس برنامه `bcd7641`: اجرا #47908218230 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47908218230؛ CI پس از ادغام مستنداتی PR #12 روی commit `6bb99d0`: اجرا #47913830710 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47913830710 (هر سه job موفق).
- نتیجه CI: **موفق در هر سه گروه Linux/SQLite/Docker، Windows smoke/portable و PostgreSQL 16 integration**.
- وضعیت branch protection در آخرین بررسی: `main` هنوز محافظت‌شده نیست و required checks اجباری نشده‌اند.

این سند مرجع فعلی را مشخص می‌کند. گزارش‌ها و checkpointهای تاریخی قدیمی‌تر، مبنای تشخیص وضعیت فعلی نیستند.

## شواهد آزمون و بسته‌بندی

### CI روی commit bcd7641

- Linux/SQLite: **52 passed, 5 skipped, 1 warning**.
- Windows/SQLite: **52 passed, 5 skipped, 1 warning**.
- PostgreSQL 16 integration: موفق؛ آزمون‌های یکپارچه‌سازی و مسیر backup/restore رمزنگاری‌شده اجرا شدند.
- Docker Compose: startup/health smoke موفق؛ هویت اتصال runtime API برابر `holding_app` بود.
- Windows portable: فایل اجرایی روی runner ویندوز اجرا شد و health احرازشده، داشبورد HTML، مسیرهای API و پایگاه SQLite بررسی شدند.
- Manifest سورس: **67/67 فایل** بدون فایل مفقود یا مغایرت هش.
- Manifest بسته Windows: **969/969 فایل** بدون فایل مفقود یا مغایرت هش.
- ZIPها از نظر ساختار و CRC بررسی شدند.

### آزمون مستقل محلی

- مجموعه آزمون SQLite توسعه، با کنارگذاشتن ماژول مخصوص PostgreSQL: **52 passed, 0 skipped, 0 failed**.
- برنامه با Uvicorn روی `127.0.0.1:8000` اجرا شد؛ `/health` و داشبورد RTL پاسخ HTTP 200 دادند.
- در یک پایگاه SQLite مجزا، ورود مدیر HTTP 200، ثبت قرارداد HTTP 201 و ثبت تأمین‌کننده HTTP 201 را بازگرداند.
- دو رویداد ممیزی `contract.created` و `supplier.created` ثبت و زنجیره آن‌ها از نظر داخلی معتبر تشخیص داده شد.
- پاسخ integrity در این smoke دارای `coverage=complete` و `chain_valid=true` بود، اما `anchored=false` و `valid=false` ماند؛ این نتیجه در نبود checkpoint مستقل بیرونی، مطابق سیاست fail-closed مورد انتظار است.
- این آزمون‌ها روی محیط ایزوله انجام شده‌اند؛ نصب و اجرای واقعی روی رایانه یا زیرساخت کاربر هنوز تأیید نشده است.

## artifactها و هش‌های تحویل از CI #47908218230

| Artifact | شناسه | انقضا |
|---|---:|---|
| holding-smart-windows-portable | 16099782585 | 2027-01-06 |
| holding-smart-source-bundle | 16099266890 | 2027-01-06 |
| holding-smart-source-manifest | 16100010457 | 2027-01-06 |

SHA-256 فایل‌های ZIP استخراج‌شده و بررسی‌شده:

- سورس: `c61587545c3d6129b9f039077b9ebd4a4b7a8646dfd0af7d033fad8b29e4e27d`
- برنامه قابل‌حمل Windows: `4c210ea3542dcc72d7dc3a1109aa69849492628cc4716f5ddbe7e679774dbfbe`
- بسته نهایی یکپارچه محلی: `d60c61209bfb93596bce8d23d78ade2a4c30dd71c8c091ba4cadd7b2b0d88f0d`

بسته نهایی یکپارچه شامل Windows portable، سورس، manifestها، راهنمای Windows، گزارش تحویل و گزارش smoke محلی است. SHA-256 manifest سطح بسته نیز تمام 7 ورودی را تأیید کرده است.

## قابلیت‌های پیاده‌سازی‌شده

### قراردادها
- ثبت و فهرست قرارداد با شماره یکتای شرکتی، الگوهای رسمی/شخصی و ایجاد قرارداد از الگو.
- نسخه‌بندی قرارداد و نمایش تاریخچه نسخه‌ها.
- گردش تأیید ترتیبی حقوقی، مالی و مدیر ارشد؛ رد، بازگشت به پیش‌نویس و الزام نسخه جدید برای ارسال مجدد.
- ممنوعیت خودتأییدی ایجادکننده و الزام حساب‌های مجزا برای مراحل تأیید یک نسخه.
- بایگانی فقط پس از تأیید نسخه جاری؛ قفل نسخه پس از بایگانی.

### امور بازرگانی
- ثبت تأمین‌کنندگان، ایجاد استعلام، دعوت تأمین‌کننده و ثبت/مقایسه پیشنهادها.
- انتخاب یک‌باره پیشنهاد برنده و ایجاد پیش‌نویس سفارش خرید به‌صورت اتمیک.
- سفارش خرید ردیف‌دار با کنترل تطبیق مبلغ ردیف‌ها با پیشنهاد منبع پیش از صدور.
- ثبت رسید جزئی/کامل با تخصیص مقدار به ردیف سفارش و کنترل تجمعی مقدار دریافتی.
- ثبت مرجوعی با تخصیص به ردیف رسید و کنترل مقدار مرجوعی تجمعی.
- دفتر سفارش با مقادیر سفارش‌شده، دریافت‌شده، مرجوعی و مانده دریافت.

### انبار پایه و داشبورد
- دفتر انبار شرکتی، کد یکتا و انبار پیش‌فرض؛ الزام انتخاب انبار فعال متعلق به همان شرکت هنگام ثبت رسید جدید.
- نمای موجودی مشتق‌شده از رسیدها منهای مرجوعی‌ها به تفکیک ردیف سفارش.
- داشبورد فارسی RTL و واکنش‌گرا برای قرارداد، الگو، تأمین‌کننده، استعلام، سفارش، رسید، مرجوعی، انبار و ممیزی.
- انتخاب شرکت از عضویت‌های واقعی کاربر و همگام‌سازی فرم‌ها و شمارنده‌ها با شرکت فعال.

### امنیت، اسناد و ممیزی
- احراز هویت گذرواژه با PBKDF2-HMAC-SHA256، نشست Bearer تصادفی و ابطال نشست.
- نقش‌های پایه `user`، `specialist`، `manager` و `senior_manager` و کنترل دسترسی مبتنی بر شرکت.
- محدودسازی پایدار تلاش ورود با پاسخ عمومی برای جلوگیری از افشای وجود حساب و شناسه‌های HMAC‌شده.
- PostgreSQL 16 با نقش‌های جدا برای bootstrap، migration، lookup احراز هویت، provision و runtime app؛ RLS اجباری برای جداول حفاظت‌شده.
- ذخیره رمزنگاری‌شده پیوست قرارداد، SHA-256، فهرست و دانلود مجاز.
- رویدادهای ممیزی و زنجیره SHA-256 مجزا برای هر شرکت؛ پوشش شناسه ردیف و زمان UTC، راستی‌آزمایی صفحه‌ای با سقف 256 رویداد و اعتبارسنجی checkpoint مستقل.
- تهیه backup سفارشی PostgreSQL با رمزنگاری AES-256-GCM و restore محافظت‌شده با backup ایمنی پیش از جایگزینی.

## مرز نسخه تحویلی

### اجرای محلی Windows
بسته portable از SQLite و loopback استفاده می‌کند و برای اجرای تک‌دستگاهی توسعه/نمایش است. نصب‌کننده MSI، Windows service، امضای کد، TLS، SSO/MFA یا استقرار چندکاربره PostgreSQL نیست و برای داده محرمانه سازمانی تأیید نشده است.

روش اجرا پس از استخراج کامل ZIP:
```powershell
.\Provision-First-User.ps1
.\Start-HoldingSmart.ps1
```
سپس `http://127.0.0.1:8000/` را باز کنید. گذرواژه مدیر اولیه به‌صورت تعاملی تنظیم می‌شود؛ آن را در آرگومان command line قرار ندهید.

### موارد الزامی پیش از تولید عملیاتی

1. اعمال حفاظت شاخه `main` با PR review و required checks برای Linux، PostgreSQL و Windows.
2. استقرار PostgreSQL در زیرساخت واقعی سازمان، تنظیم TLS/reverse proxy، مدیریت اسرار و pooling.
3. اتصال SSO/MFA، بازیابی حساب، سیاست‌های تفویض و جداسازی دقیق مجوزهای حقوقی/مالی/اجرایی.
4. ذخیره مستقل WORM/off-site رخدادهای ممیزی و برنامه زمان‌بندی‌شده برای export، retention و replay checkpointهای head زنجیره.
5. زمان‌بندی backup رمزنگاری‌شده خارج از سایت، escrow/rotation کلیدها و تمرین‌های دوره‌ای disaster recovery.
6. بازبینی امنیتی مستقل، آزمون نفوذ، بررسی وابستگی‌ها و آزمون E2E مرورگر.
7. آزمون بار واقعی برای بیش از 500 کاربر.
8. سرویس/نصب‌کننده Windows، امضای کد و کنترل ACL میزبان در صورت نیاز به نصب بومی Windows.
9. تکمیل انبارداری در صورت نیاز عملیاتی: SKU، تبدیل واحد، سری/بچ، بازرسی، حواله، انتقال، تعدیل، انبارگردانی و ارزش‌گذاری.

**نتیجه:** نسخه سورس و بسته portable قابل اجرا و در محیط‌های CI/آزمون ایزوله بررسی شده‌اند. مسیر PostgreSQL و Compose نیز در CI آزمون شده است. این شواهد جایگزین استقرار در زیرساخت کاربر یا تأییدیه امنیتی/عملیاتی تولید نیستند.


## Supplier lifecycle management — implementation candidate 2026-12-09

- Added company-scoped `PATCH /api/commercial/suppliers/{supplier_id}` for supplier profile fields (name, registration identifier, contact, email, phone) and active/inactive state. Company ID and supplier code remain immutable to preserve references.
- Writes require specialist or higher membership; row locks serialize profile updates and lifecycle status changes with concurrent procurement operations. Cross-company access returns no supplier record.
- Inactive suppliers remain visible in registers and historical transactions, but cannot be invited to new RFQs, submit new quotations, or be selected for a new purchase order. Existing records are retained.
- Added audit events containing changed field names/status only, not supplier contact/identity values; no-op requests do not append audit events.
- Added Persian UI edit/status controls and SQLite/PostgreSQL role/tenant integration tests. This candidate must pass the complete CI matrix before merge.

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

---

## Current execution checkpoint — 2026-12-10 — receiving quality candidate

This entry supersedes the warehouse feature boundary above for the local candidate only. The GitHub repository remains the canonical shared source; no source commit for the following local changes has yet been created.

### Baseline and repository state

- Recovered source candidate: `HoldingSmart_InventoryCatalog_UOM_Candidate_0.9.1_2026-12-10.zip`, outer SHA-256 `5d8b6fe77679b6e6fa526810152c0b3deb8bc561b69ce26a460f8c8507c90d8b`.
- Baseline application commit from the still-open PR #38: `95903258e2ed3d85393f1ef41f17521ef501538c`; PR #38 is not merged.
- GitHub Actions run `48489729744` was rechecked during this work. Linux test and Windows smoke jobs succeeded; PostgreSQL 16 integration remained in progress at `tests/test_postgres_integration.py`. It validates the earlier PR #38 source, not this local candidate.
- Branches `feat/inventory-catalog-uom-2026-12-10` and `feature/inventory-catalog-uom-2026-12-10` remain empty at the baseline commit. No PR #39 has been created; no inventory/quality source change is committed or pushed.

### Local implementation added

- PostgreSQL migration `027_receipt_quality_inspection.sql` adds constrained receipt-line quality status, inspection note, inspector and timestamp; a database trigger prevents invalid status changes and makes rejection terminal.
- SQLite initialization applies equivalent additive fields and transition controls. Historical receipt lines default to accepted to preserve existing stock; new receipt lines are explicitly pending.
- Specialist API route `PATCH /api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/items/{receipt_item_id}/quality` supports accepted, quarantined and rejected outcomes, requires a reason for quarantine/rejection, writes the inspector and timestamp, and appends a hash-chained audit event.
- Inventory projection now separates accepted, pending, quarantined and rejected stock. Only accepted items contribute to usable on-hand quantity; catalogue-linked quantities remain converted to the item base unit.
- RTL receipt table exposes quality disposition controls; inventory grid displays all quality buckets.
- The prior catalog/UOM candidate and legacy free-text purchase-order paths remain in place.

### Local test evidence and limits

- `python -m compileall -q app migrations tests`: passed.
- `node --check app/static/app.js`: passed.
- Focused commercial/dashboard tests: 13 passed.
- Full non-PostgreSQL suite: 106 passed, 1 skipped, 0 failed. The skipped PDF test cannot import optional `arabic_reshaper` in this environment.
- PostgreSQL integration tests were not runnable locally because the `psycopg` driver and PostgreSQL service are unavailable; migration 027 remains unverified pending PostgreSQL 16 CI.
- No claim is made that the candidate is deployed, merged, installed on the user's computer, or production-ready.

### Remaining implementation and release gates

- Run this candidate through PostgreSQL 16 migration/RLS/integration CI; resolve any failures before opening/advancing its PR.
- Commit and push the full candidate source to the GitHub feature branch, then open a stacked PR against the approved PR #38 head; this transfer has not yet been completed.
- Rebuild and verify the Windows portable artifact from the new candidate after CI is available.
- Continue with lot/batch/serial and expiry traceability, then stock issue/consumption, transfers, adjustments, stocktaking and valuation.
- Independent security review, SSO/MFA, TLS/secrets, WORM/off-site audit, backup/DR, 500+ load, E2E/WCAG and operational sign-off remain production gates.

Overall project percentage remains unquantified: a complete, agreed requirements denominator and end-to-end acceptance matrix are not yet available.


## Inventory transfer candidate — 2026-12-10

The local candidate now supports immutable same-company warehouse transfers for catalog-linked items. Transfers are posted atomically in base-unit thousandths, reject duplicate item lines, require two different active company warehouses, check source on-hand stock after quality disposition, supplier returns and previous transfers, and update inventory projections for both warehouses. PostgreSQL Migration 029 creates RLS-protected transfer tables and database triggers for tenant/catalog/warehouse validation, source-availability control and immutability. The Persian RTL dashboard includes a multi-line transfer form and a transfer register. This remains a local candidate pending PostgreSQL 16 validation and GitHub publication.

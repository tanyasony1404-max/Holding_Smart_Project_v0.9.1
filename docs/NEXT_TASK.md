# NEXT TASK — Holding Smart v0.9.1 — وضعیت واقعی Candidate148 — 2026-12-26

## وضعیت شاخه و انتشار
- مخزن: tanyasony1404-max/Holding_Smart_Project_v0.9.1.
- خط مبنا: Candidate145.3، commit 7d0f39b1adcd6ec6c3aa428dd4d00b4d3d4fd754.
- شاخه: feature/candidate-148-ocr-worker-identity-2026-12-25.
- آخرین HEAD کد و README بررسی‌شده پیش از همگام‌سازی اسناد تحویل: 6a9916a819ec7c053d876966340af93385b0910b.
- PR #167: Candidate148 — dedicated OCR worker identity and canonical audit attribution؛ وضعیت Open / Draft / Unmerged؛ base شاخه Candidate145.3؛ main تغییر نکرده است.
- اجرای دقیق CI روی HEAD فوق: GitHub Actions run #51986280539؛ پنج job از پنج job با نتیجه SUCCESS.

## شواهد آزمون روی HEAD دقیق
- Linux pytest: 385 passed، 65 skipped، دو warning.
- Windows pytest: 385 passed، 65 skipped، دو warning.
- PostgreSQL 16 integration: موفق؛ شامل migrationهای 046/047 و آزمون‌های هویت/ACL سرویس OCR.
- Browser E2E با Chromium و چرخه احراز هویت‌شده قرارداد: موفق.
- OCR engine smoke واقعی روی تصویر و PDF با Tesseract، Poppler و داده‌های زبانی فارسی/انگلیسی: موفق.
- Docker build و PostgreSQL Compose runtime smoke: موفق.
- Windows launcher و Portable EXE در حالت اشغال بودن پورت 8000، پورت آزاد انتخاب کردند؛ در اجرای CI به‌ترتیب 52849 و 52879.
- استخراج guided installer و اعتبارسنجی manifest موفق؛ هش 1513 فایل داخل Portable برابر 1513/1513.
- warningها و skippedها همچنان باید در گزارش بمانند و skipped به‌عنوان PASS شمرده نشوند. هشدار غیرمسدودکننده PyInstaller درباره نبودن hidden import اختیاری psycopg_binary._uuid نیز ثبت شده است.

## محدوده Candidate148
- هویت اختصاصی و کم‌اختیار document_ocr_worker؛ حساب باید فعال و مجموعه نقش‌های آن دقیقاً همین یک نقش باشد.
- انتساب canonical هویت و ایمیل audit از حساب فعال پایگاه داده؛ نه از متغیر محیطی.
- محدودسازی claim، تمدید lease، completion، failure و خواندن سند منبع پین‌شده به هویت سرویس OCR.
- حفظ مرز نقش انسانی برای enqueue/status و بازبینی انسانی.
- migrationهای forward-only شماره 046 و 047؛ تابع PostgreSQL از نوع SECURITY DEFINER با مالک محدود، REVOKE از PUBLIC و EXECUTE برای holding_app.
- آزمون‌های SQLite/PostgreSQL برای نقش انحصاری، وضعیت فعال حساب، انتساب canonical و ACL.

## Artifactهای اجرای دقیق CI #51986280539
| Artifact | ID | اندازه ZIP بیرونی |
| --- | ---: | ---: |
| holding-smart-source-bundle | 17927251908 | 870,422 bytes |
| holding-smart-source-manifest | 17927246885 | 13,409 bytes |
| holding-smart-windows-portable | 17927516203 | 44,528,264 bytes |

- SHA-256 فایل‌های ZIP بیرونی: source = 64a08496fd775b0b3617df1b6b47d3874458003111c72bda5323c9b0098cdc54؛ manifest = 720f15666cdfeb1629aa8d3d1e95b804b2b94fb7506e4bf8db3adf9185ba685e؛ Windows = 9d9265456f997521d8c87e94e59086b32fcf5b6b4b18952b4f8bb9ba508b7eb1.
- Source ZIP داخلی: 897,274 bytes؛ SHA-256 = 52125bb357d060b0478c4ab7c3eea4ce20c37142b7ca? 
- اصلاح: SHA-256 دقیق Source ZIP داخلی = 52125bb357d060b0478c4ab7c3eea4ce20c37142b7ca?
- Windows Portable ZIP داخلی: 44,788,244 bytes؛ SHA-256 = e981ff782b3842e365df02d93e24199aa72600c20f5c028dbfdbcfedefbc2c6c؛ CRC سالم، 1519 عضو و 1513/1513 فایل checksum-valid؛ HoldingSmart.exe موجود است.
- Source manifest شامل 259 فایل و 259/259 hash match است.
- artifactهای GitHub در 2027-01-25 منقضی می‌شوند؛ بسته Dropbox برای تحویل پایدارتر استفاده شود.

## بسته ترکیبی ذخیره‌شده در Dropbox
- نسخه مرجع بسته برای دانلود و تست: /Holding_Smart_Project_v0.9.1/05_Final_Handover/HoldingSmart_Candidate148_Final_Delivery_2026-12-26_rev2.zip.
- اندازه: 45,402,615 bytes؛ SHA-256 محلی: 37bdbb28ca79457b6a5a6b2db9b7fdcb40358f0a0278beb04326f16fb5161827.
- Dropbox content_hash برگشتی 584f779b5a5cfa7d159193f73ef2e2cded4ccdb9291d36536a7e6f84c2a3fb96 با محاسبه محلی Dropbox block-hash تطبیق داده شد.
- sidecar مجاور .zip.sha256 بارگذاری و مجدداً خوانده شد؛ متن آن با SHA-256 بسته مطابقت داشت.
- CRC بسته سالم؛ 6/6 ورودی checksum بسته معتبر؛ Source برابر 259/259 و Windows Portable برابر 1513/1513 تأیید شده‌اند.
- بسته اول و ZIP تاریخی حفظ شده‌اند و overwrite نشده‌اند. برای نسخه فعلی از فایل rev2 استفاده شود.

## اجرای تست محلی Windows
Portable تک‌دستگاهی:
1. ZIP مربوط به Windows Portable را کامل در یک مسیر قابل‌نوشتن استخراج کنید.
2. PowerShell را در ریشه پوشه باز کنید.
3. فرمان .\Provision-First-User.ps1 را اجرا کنید و گذرواژه مدیر اولیه را در prompt وارد کنید.
4. فرمان .\Start-HoldingSmart.ps1 را اجرا کنید؛ URL داشبورد در ترمینال چاپ می‌شود و با Ctrl+C برنامه متوقف می‌شود.
5. اگر پورت 8000 اشغال باشد، launcher پورت آزاد انتخاب می‌کند.

Portable فقط SQLite و loopback تک‌دستگاهی است؛ سرویس Windows، PostgreSQL چندشرکتی، TLS، SSO/MFA یا OCR engine را نصب نمی‌کند و برای اطلاعات محرمانه یا production مناسب نیست. برای OCR باید Tesseract/Poppler و traineddata و worker را جداگانه طبق راهنمای سورس نصب کرد.

## ترتیب ادامه کار
1. اجرای بازبینی مستقل کد روی tenant/session binding، نقش‌های انحصاری، ACL تابع SECURITY DEFINER و migration compatibility؛ بدون تغییر migration اعمال‌شده و بدون backfill کردن migration 044 در پایگاه‌هایی که 045 را ثبت کرده‌اند.
2. همگام‌سازی اسناد تحویل و اجرای CI مجدد روی HEAD پس از اصلاح مستندات؛ artifactهای جدید فقط از همان run و commit گرفته و به‌صورت نسخه جدید بسته‌بندی شوند.
3. Candidate149 را بر اساس یافته‌های قطعی بازبینی امنیتی/سازگاری و آزمون رگرسیون تعریف کنید؛ قبل از تغییر کد، مسیر tenant و قراردادهای موجود را حفظ کنید.
4. تکمیل UAT دستی فارسی/حقوقی، ارزیابی WCAG، دقت OCR حقوقی، malware scanning/quarantine، SSO/MFA، KMS، SBOM/provenance/signing، ممیزی WORM/off-host، backup/restore/DR و load/soak برای بیش از 20 شرکت و 500+ کاربر.

## مرز انتشار و درصد
GO-LIVE = NO-GO. Candidate148 فقط در branch و PR بازِ غیرادغام‌شده قرار دارد؛ موفقیت CI به‌معنی UAT، تأیید امنیت مستقل یا آمادگی Production نیست. درصد کل پروژه NOT CERTIFIED است، چون WBS وزن‌دار و baseline مصوب وجود ندارد. عدد تاریخی 43.75% یا درصد jobهای CI به‌عنوان درصد پروژه استفاده نشود.
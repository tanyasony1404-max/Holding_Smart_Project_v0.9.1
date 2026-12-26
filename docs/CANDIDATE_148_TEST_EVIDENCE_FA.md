# شواهد آزمون و تمامیت Candidate148 — به‌روزرسانی 2026-12-26

## شناسه منبع و محدوده

- مخزن: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`
- خط مبنا: Candidate145.3، commit `7d0f39b1adcd6ec6c3aa428dd4d00b4d3d4fd754`.
- شاخه: `feature/candidate-148-ocr-worker-identity-2026-12-25`.
- HEAD دقیق تأییدشده در CI: `37505fb53636ca4df00f9f7a542add38e72035df`.
- PR #167: Draft/Open/Unmerged؛ [لینک PR](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/167).
- CI: [run #51836607941](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51836607941)، exact-head، نتیجه SUCCESS.

## نتیجه آزمون CI روی HEAD دقیق

| Job | نتیجه |
| --- | --- |
| test — Linux / pytest | SUCCESS؛ 385 passed، 65 skipped، 2 warnings |
| postgres-integration — PostgreSQL 16 | SUCCESS؛ شامل تست هویت OCR، ترتیب migrationها و ACL |
| browser-e2e — Chromium authenticated | SUCCESS |
| ocr-engine-smoke — Tesseract / Poppler | SUCCESS؛ smoke واقعی تصویر و PDF با زبان‌های فارسی/انگلیسی |
| windows-smoke | SUCCESS؛ 385 passed، 65 skipped، 2 warnings؛ launcher و Portable EXE اجرا شدند |

در Windows، وقتی پورت 8000 اشغال بود، launcher روی پورت 58028 و Portable EXE روی پورت 58052 بالا آمدند. health احرازشده، داشبورد و API بررسی شدند. راهنمای installer در CI در حالت ExtractOnly اجرا شد و SHA-256 تعداد 1513 فایل Portable را تأیید کرد.

## شواهد آزمون‌های هدفمند محلی قبلی

مجموع 74 تست در گروه‌های مستقل اجرا شده بود:
- authentication: 16 passed
- OCR worker: 8 passed
- migration runner و release manifest: 13 passed
- document extraction، OCR CLI و document reconciler: 16 passed
- requirement traceability و standards register: 21 passed

این شواهد تاریخی/هدفمند هستند و جایگزین full-suite یا CI نیستند؛ full CI دقیق بالاتر، مرجع نهایی این نسخه است.

## تمامیت artifactهای run #51836607941

Artifact IDها:
- Source bundle: `17868097041`، 866,969 bytes.
- Source manifest: `17868251747`، 13,411 bytes.
- Windows Portable: `17868885162`، 44,526,755 bytes.
- انقضای artifactها: 2027-01-24.

نتیجه دریافت و بررسی در محیط کاری:
- هر سه ZIP بیرونی بدون خطای CRC باز شدند.
- Source bundle داخلی: 893,997 bytes، SHA-256 `60ca263ac6357b6503215ce81a5939d11769e819a28a0b21befe08e9141857f6`؛ 273 عضو ZIP شامل فایل‌ها و مسیرهای پوشه.
- Manifest خام: 27,789 bytes؛ 259 ردیف معتبر، 259/259 match، missing=0، mismatch=0.
- Windows Portable داخلی: 44,786,931 bytes، SHA-256 `3dbb6293759c25434f0fdfa66f1f6469a6cbbd9f82a8d761cd2694beb73baf6e`؛ CRC PASS، 1519 عضو ZIP و فایل `HoldingSmart.exe` موجود.
- SHA-256 ZIPهای بیرونی GitHub: source `dc40ab96682e9348052934af1ccdc5789dcf3e1b0e18c6cec77fc0f680183790`؛ manifest `075c87f52dd8e5635dbe65f1c8265ed1199a2722c5386a9219b7590193567d47`؛ Windows `cc64c6b906ef222780ccaeca11e398fbf07edfc1998aed2c9a531c6a727d87ec`.

## هشدارها و محدودیت‌ها

- دو warning گزارش‌شده در pytest Linux/Windows باقی مانده‌اند؛ jobها موفق‌اند، اما warningها حذف یا حل‌شده تلقی نمی‌شوند.
- skipped tests برابر 65 در هر suite است؛ علل skip باید با محیط و markهای تست سنجیده شود؛ این تعداد را PASS محسوب نکنید.
- CI روی runnerهای ایزوله GitHub اجرا شده است؛ نصب روی رایانه کاربر یا زیرساخت واقعی سازمان در این نوبت انجام نشده است.
- Browser E2E و OCR smoke، آزمون‌های محدود تعریف‌شده در workflow هستند و جایگزین UAT فارسی، ارزیابی کیفیت/دقت حقوقی OCR یا آزمون جامع دسترس‌پذیری نیستند.
- Security review/pentest مستقل، SSO/MFA، KMS، malware scan/quarantine، SBOM/provenance/signing، WORM/off-host audit، backup/restore/DR و آزمون بار 20+ شرکت و 500+ کاربر هنوز شواهد تکمیل‌شده ندارند.
- PR #167 هنوز Draft/Open/Unmerged است؛ `main` تغییر نکرده؛ GO-LIVE = NO-GO.
- درصد کل پروژه به علت نبود WBS وزن‌دار و baseline مصوب، NOT CERTIFIED است.

## نتیجه

Candidate148 exact-head CI در هر پنج job موفق و artifactهای همان run دریافت و از نظر CRC/manifest/hash کنترل شده‌اند. این نتیجه، آمادگی نسخه برای بررسی و تست کنترل‌شده را ثابت می‌کند، نه تأیید تولید عملیاتی یا تأیید امنیت مستقل.

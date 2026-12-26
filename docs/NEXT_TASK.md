# NEXT TASK — Holding Smart v0.9.1 — وضعیت Candidate148 — 2026-12-26

## وضعیت اجرایی تأییدشده

- خط مبنا: Candidate145.3، commit `7d0f39b1adcd6ec6c3aa428dd4d00b4d3d4fd754`.
- شاخه Candidate148: `feature/candidate-148-ocr-worker-identity-2026-12-25`.
- HEAD تأییدشده Candidate148 در CI: `37505fb53636ca4df00f9f7a542add38e72035df`.
- PR #167: [Candidate148 — dedicated OCR worker identity and canonical audit attribution](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/167) — Draft / Open / Unmerged؛ base شاخه Candidate145.3؛ `main` تغییر نکرده است.
- اجرای دقیق CI: [run #51836607941](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51836607941)؛ نتیجه SUCCESS در هر پنج job: test، postgres-integration، browser-e2e، ocr-engine-smoke و windows-smoke.
- Linux pytest: 385 passed، 65 skipped، 2 warnings.
- Windows pytest: 385 passed، 65 skipped، 2 warnings. Windows launcher در حالی که پورت 8000 اشغال بود پورت 58028 و Portable EXE پورت 58052 را خودکار انتخاب کرد؛ SHA-256 تعداد 1513 فایل بسته Portable تأیید شد.
- PostgreSQL 16 integration، آزمون ACL/هویت اختصاصی OCR و migrationهای 046/047 موفق؛ Chromium authenticated E2E موفق؛ smoke واقعی Tesseract/Poppler برای تصویر و PDF موفق.
- هشدارها و skipها باید در گزارش نهایی باقی بمانند؛ PASS شدن jobها به معنی حذف هشدار یا پوشش همه آزمون‌های دستی نیست.

## تغییرات Candidate148

- افزودن نقش سرویس کم‌اختیار و انحصاری `document_ocr_worker`.
- رد حساب غیرفعال یا حساب دارای نقش انسانی/ترکیبی؛ تنها مجموعه نقش مجاز برای worker برابر `{document_ocr_worker}` است.
- انتساب canonical هویت و ایمیل audit از حساب فعال پایگاه داده، نه از متغیر محیطی.
- محدودسازی claim، تمدید lease، completion، failure و خواندن سند منبع به هویت اختصاصی OCR؛ مسیرهای صف و بازبینی انسانی همچنان تحت نقش‌های مجاز انسانی می‌مانند.
- migrationهای forward-only 046 و 047؛ تابع PostgreSQL با SECURITY DEFINER، مالک محدود، REVOKE از PUBLIC و EXECUTE برای holding_app.
- تست‌های SQLite/PostgreSQL برای نقش انحصاری، حساب فعال، انتساب canonical و ACL.

## Artifactهای دقیق run #51836607941

| نوع | Artifact ID | اندازه ZIP بیرونی | وضعیت |
| --- | ---: | ---: | --- |
| Source bundle | 17868097041 | 866,969 bytes | دریافت شد |
| Source manifest | 17868251747 | 13,411 bytes | دریافت شد |
| Windows Portable | 17868885162 | 44,526,755 bytes | دریافت شد |

Artifactهای GitHub تا 2027-01-24 منقضی نمی‌شوند. ZIPهای داخلی پس از استخراج:
- Source ZIP: 893,997 bytes؛ SHA-256: `60ca263ac6357b6503215ce81a5939d11769e819a28a0b21befe08e9141857f6`.
- Manifest خام: 27,789 bytes؛ 259/259 فایل با تطبیق SHA-256، بدون missing یا mismatch.
- Windows Portable ZIP: 44,786,931 bytes؛ SHA-256: `3dbb6293759c25434f0fdfa66f1f6469a6cbbd9f82a8d761cd2694beb73baf6e`؛ CRC سالم، 1519 عضو و `HoldingSmart.exe` موجود.
- ZIPهای outer artifact نیز از نظر CRC سالم‌اند؛ SHA-256 آن‌ها به ترتیب source `dc40ab96682e9348052934af1ccdc5789dcf3e1b0e18c6cec77fc0f680183790`، manifest `075c87f52dd8e5635dbe65f1c8265ed1199a2722c5386a9219b7590193567d47`، Windows `cc64c6b906ef222780ccaeca11e398fbf07edfc1998aed2c9a531c6a727d87ec` است.

## ذخیره‌سازی

- فایل قدیمی Dropbox در `/Holding_Smart_Project_v0.9.1/HoldingSmart_Candidate148_Delivery.zip` با اندازه 936,222 bytes موجود است و نباید با این خروجی جدید overwrite شود.
- بسته یکپارچه 45,717,413 بایتی با SHA-256 `b38ab7c5d804c8ac179bdd980f832c9f957d086f372761e3c88a98d3230eeb0f` در checkpoint قبلی ثبت شده بود؛ فایل آن در runtime قبلی ساخته شده، در این runtime از همان مسیر وجود نداشت و در Dropbox upload نشده بود. وضعیت آن را ذخیره‌شده در Dropbox تلقی نکنید.
- در ادامه باید خروجی‌های artifact همین run را در بسته جدید تجمیع، checksum را ثبت، و upload باینری Dropbox را جداگانه read-back و تأیید کرد.

## ترتیب ادامه کار

1. بررسی مستقل امنیتی identity/tenant binding، تابع SECURITY DEFINER، مجوزهای role و migration compatibility روی پایگاه‌های موجود؛ بدون backfill یا تغییر migration اعمال‌شده.
2. تکمیل و بازبینی مستندات تحویل و اجرای مجدد CI روی HEAD جدید پس از هر commit مستنداتی.
3. تولید بسته واحد source + manifest + Windows Portable و ثبت SHA-256؛ سپس ذخیره باینری در Dropbox و read-back واقعی آن.
4. اجرای نصب و پذیرش دستی فارسی توسط نمایندگان نقش‌ها؛ آزمون دسترس‌پذیری، دقت OCR فارسی/حقوقی، malware scan/quarantine و تأیید مالکین.
5. تکمیل SSO/MFA، KMS/چرخه اسرار، SBOM/provenance/signing، ممیزی WORM/off-host، backup/restore/DR، monitoring/runbooks و آزمون بار/soak برای بیش از 20 شرکت و 500+ کاربر.

## مرز انتشار و درصد

`GO-LIVE = NO-GO`. Candidate148 فقط روی branch و PR بازِ غیرادغام‌شده است؛ شواهد CI روی exact HEAD معتبرند و به `main` یا production تعمیم داده نمی‌شوند. درصد کل پروژه `NOT CERTIFIED` است، چون WBS وزن‌دار و baseline مصوب وجود ندارد. عدد تاریخی 43.75% یا درصد jobهای CI به‌عنوان درصد تکمیل کل پروژه استفاده نشود.

# Candidate 083 — تکرارپذیری امن ثبت مدرک امضای قرارداد

Date: 2026-12-13

## مسئله
فرمان ثبت مدرک امضا پیش از این Idempotency-Key نداشت. در صورت commit شدن مدرک و رویداد ممیزی ولی گم‌شدن پاسخ شبکه، کاربر با ارسال دوباره درخواست HTTP 409 دریافت می‌کرد، بدون آنکه پاسخ ثبت موفق قبلی بازیابی شود.

## پیاده‌سازی
- هدر اختیاری `Idempotency-Key` به `POST /api/contracts/{contract_id}/signatures` افزوده شد.
- fingerprint شامل company، contract، نسخه سند، document ID و SHA-256، مشخصات امضاکننده/سمت/مرجع اختیار، روش امضا و زمان UTC امضا است.
- کلید با company، کاربر احراز‌شده و نوع عملیات scope می‌شود.
- ثبت کلید، شواهد امضا، رویداد ممیزی و پاسخ HTTP 201 در همان تراکنش انجام می‌شوند.
- تکرار همان درخواست پاسخ اصلی را با `Idempotency-Replayed: true` بازمی‌گرداند؛ تغییر payload با همان کلید HTTP 409 می‌دهد.
- replay پیش از lifecycle gate انجام می‌شود تا درخواست ثبت‌شده پس از بایگانی قرارداد یا ایجاد نسخه بعدی نیز پاسخ اصلی را بازیابی کند. بررسی مجوز، مالکیت قرارداد و اتصال document به همان شرکت/قرارداد همچنان قبل از replay انجام می‌شود.
- یک کلید تازه برای ثبت جدید پس از بایگانی یا برای نسخه غیرجاری پذیرفته نمی‌شود؛ کنترل نسخه جاریِ تأییدشده و کنترل بایگانی در API و trigger دیتابیس حفظ شده‌اند.
- داشبورد کلید pending را per company/contract/document در sessionStorage نگه می‌دارد و فقط پس از پاسخ موفق پاک می‌کند.

## آزمون‌ها
- SQLite: replay، mismatch، replay پس از archive و رد payload متفاوت پس از archive.
- PostgreSQL 16: دو درخواست هم‌زمان برای همان مدرک/کلید؛ دو پاسخ 201 یکسان و دقیقاً یک پاسخ replay؛ payload متفاوت با همان کلید باید 409 بدهد.
- CI Linux، PostgreSQL 16، Windows، Docker Compose و Windows Portable smoke برای release candidate.

## مرز دامنه
این تغییر فقط ثبت شاهد امضا را پوشش می‌دهد و نه تأیید حقوقی امضا، هویت/اختیار واقعی امضاکننده یا اعتبار رمزنگاری امضای الکترونیکی. بررسی مستقل همچنان باید توسط فردی غیر از ثبت‌کننده انجام شود. بایگانی همچنان منوط به تکمیل همه مراحل تأیید و پذیرش آخرین بررسی مستقل همه شواهد امضای نسخه جاری است.


## Verified CI result — SUCCESS (2026-12-13)

Validated application-code commit: `3ef1b542daa312f2fb63cf8972347bd5812aa9a8`.
CI: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/49119954416

- Linux: 212 passed, 37 skipped, 1 warning.
- Windows: 212 passed, 37 skipped, 1 warning.
- PostgreSQL 16 integration: SUCCESS, including concurrent signature-evidence submission.
- Docker images and PostgreSQL Docker Compose runtime smoke: SUCCESS.
- Windows launcher and standalone portable EXE smoke: SUCCESS.
- Source Manifest and extracted source archive: 153/153 verified.
- Windows Portable SHA-256 Manifest: 1,510/1,510 entries verified with no missing files or mismatches.

PR #96 remains open and unmerged; the validated code commit is not a main-branch release. GO-LIVE remains NO-GO.

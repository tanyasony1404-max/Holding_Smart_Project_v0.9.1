# شواهد آزمون و تمامیت Candidate148 — 2026-12-26

## شناسه منبع و محدوده
- مخزن: tanyasony1404-max/Holding_Smart_Project_v0.9.1.
- شاخه: feature/candidate-148-ocr-worker-identity-2026-12-25.
- HEAD دقیق مبنای CI: 6a9916a819ec7c053d876966340af93385b0910b.
- PR #167: Draft / Open / Unmerged؛ base Candidate145.3؛ main دست‌نخورده است.
- موضوع: هویت اختصاصی کم‌اختیار OCR worker و انتساب canonical ممیزی.

## CI دقیق
- GitHub Actions run #51986280539.
- نتیجه هر پنج job: SUCCESS — test، postgres-integration، browser-e2e، ocr-engine-smoke، windows-smoke.
- Linux pytest: 385 passed، 65 skipped، 2 warnings.
- Windows pytest: 385 passed، 65 skipped، 2 warnings.
- PostgreSQL 16 integration و آزمون ACL/هویت worker با migrationهای 046/047: موفق.
- Chromium authenticated contract lifecycle E2E: موفق.
- Tesseract/Poppler image و PDF smoke با traineddata فارسی/انگلیسی: موفق.
- Docker build و PostgreSQL Compose runtime smoke: موفق.
- Windows launcher هنگام اشغال پورت 8000 پورت 52849 و Portable EXE خارج از checkout پورت 52879 را انتخاب کرد؛ guided installer extraction و manifest check موفق.
- PyInstaller یک warning غیرمسدودکننده درباره hidden import اختیاری psycopg_binary._uuid گزارش کرد؛ Portable EXE در smoke test مستقل موفق بود.

## Artifactهای همان اجرای CI
| Artifact | ID | اندازه ZIP بیرونی | SHA-256 بیرونی |
| --- | ---: | ---: | --- |
| Source bundle | 17927251908 | 870,422 bytes | 64a08496fd775b0b3617df1b6b47d3874458003111c72bda5323c9b0098cdc54 |
- Source ZIP داخلی: 897,274 bytes؛ SHA-256 = 52125bb357d060b0478c4ab7c3eea4ce20c37142b7bca1946b00867f4194d736.
| Source manifest | 17927246885 | 13,409 bytes | 720f15666cdfeb1629aa8d3d1e95b804b2b94fb7506e4bf8db3adf9185ba685e |
| Windows Portable | 17927516203 | 44,528,264 bytes | 9d9265456f997521d8c87e94e59086b32fcf5b6b4b18952b4f8bb9ba508b7eb1 |

- ZIPهای بیرونی CRC-valid بودند.
- Source manifest: 259 ورودی؛ 259/259 hash match؛ missing=0، mismatch=0.
- Windows Portable داخلی: 44,788,244 bytes؛ SHA-256 = e981ff782b3842e365df02d93e24199aa72600c20f5c028dbfdbcfedefbc2c6c؛ CRC سالم؛ 1519 عضو؛ HoldingSmart.exe موجود؛ SHA256SUMS.txt برابر 1513/1513.
- انقضای artifactها: 2027-01-25.

## بسته تحویل پایدار Dropbox
- مسیر مرجع: /Holding_Smart_Project_v0.9.1/05_Final_Handover/HoldingSmart_Candidate148_Final_Delivery_2026-12-26_rev2.zip.
- اندازه: 45,402,615 bytes.
- SHA-256 محلی: 37bdbb28ca79457b6a5a6b2db9b7fdcb40358f0a0278beb04326f16fb5161827.
- Dropbox content_hash: 584f779b5a5cfa7d159193f73ef2e2cded4ccdb9291d36536a7e6f84c2a3fb96؛ مقدار Dropbox با محاسبه محلی تطبیق داده شد.
- sidecar هش جداگانه بارگذاری و read-back شد؛ مقدار با SHA-256 بسته یکسان است.
- ZIP نهایی CRC سالم؛ 6/6 ورودی checksum معتبر؛ Source manifest 259/259 و Windows Portable 1513/1513 معتبر.
- بسته شامل source، manifest، Windows Portable همان run، راهنمای فارسی، شواهد CI، checkpoint و inventory هش است.

## محدودیت شواهد
- 65 تست skip شده در هر suite، PASS محسوب نمی‌شوند؛ دو warning pytest باقی مانده‌اند.
- CI روی runnerهای ایزوله GitHub اجرا شده است؛ نصب روی رایانه کاربر یا زیرساخت واقعی سازمان در این نوبت انجام نشده است.
- Browser E2E و OCR smoke جایگزین UAT فارسی/حقوقی، سنجش کیفیت OCR حقوقی یا ارزیابی جامع دسترس‌پذیری نیستند.
- بازبینی مستقل امنیتی و penetration test، SSO/MFA، KMS، malware scanning/quarantine، SBOM/provenance/signing، WORM/off-host audit، backup/restore/DR و load/soak برای بیش از 20 شرکت و 500+ کاربر هنوز شواهد تکمیل‌شده ندارند.
- PR #167 باز و Draft است؛ main تغییر نکرده؛ GO-LIVE = NO-GO.
- درصد کل پروژه NOT CERTIFIED است؛ WBS وزن‌دار و baseline مصوب وجود ندارد.

## نتیجه
Candidate148 روی HEAD دقیق 6a9916a819ec7c053d876966340af93385b0910b در پنج job CI موفق شده و سه artifact همان اجرا از نظر CRC، manifest و SHA-256 بررسی شده‌اند. این نتیجه آمادگی بررسی و تست کنترل‌شده را ثابت می‌کند، نه تأیید production یا گواهی امنیت مستقل.
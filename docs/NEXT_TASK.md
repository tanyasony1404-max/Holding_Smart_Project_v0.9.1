# NEXT TASK — Holding Smart v0.9.1 — وضعیت و ادامه واقعی پروژه — 2026-12-26

## وضعیت فعلی شاخه‌ها و PRها
- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Candidate148 branch: `feature/candidate-148-ocr-worker-identity-2026-12-25`، آخرین head مستندات `b6b10de08ac6e8fe0bc126b9a20fe1a654af6eb9`، PR #167 Draft/Open/Unmerged.
- Candidate149 branch: `feature/candidate-149-revocable-ocr-worker-session-2026-12-26`، PR #168 Draft/Open/Unmerged، base آن Candidate148 با SHA بالا است.
- کد/آزمون Candidate149: commit `aeecbe14b842c08b56429ff97d6308782aa14789`.
- آخرین ثبت شواهد Candidate149: commit `70fa5e27c217ee9bf54565be44af43eb50e5b0b5`. تغییرات اخیر مستنداتی‌اند؛ هیچ merge یا تغییر در `main` انجام نشده است.

## Candidate149 — تغییر اجرایی
- CLI از `HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN` برای ورود Bearer استفاده می‌کند؛ `HOLDING_SMART_DOCUMENT_WORKER_USER_ID` به‌تنهایی credential نیست.
- `canonical_document_ocr_worker_actor` hash نشست را در هر عملیات از پایگاه داده بازاعتبارسنجی می‌کند: active، منقضی‌نشده، لغونشده، حساب فعال و user ID منطبق.
- PostgreSQL از تابع محدود `holding_private.resolve_active_session` استفاده می‌کند؛ SQLite نیز session/user را مستقیماً بررسی می‌کند.
- اعتبارسنجی در claim، تمدید lease، خواندن سند منبع پین‌شده، completion و failure اعمال می‌شود.
- نقش در شرکت باید دقیقاً `{document_ocr_worker}` باشد؛ ایمیل ممیزی فقط از DB خوانده می‌شود. هیچ migration جدیدی در Candidate149 اضافه نشده است.
- نشست ۱۲ ساعت عمر دارد؛ refresh خودکار پیاده نشده است. secret manager، چرخش امن token و restart کنترل‌شده supervisor باید قبل از production عملیاتی شوند.

## شواهد آزمون و تحویل
- [CI #1740](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51992173343) روی کد/تست Candidate149: پنج job از پنج job SUCCESS.
- [CI #1746](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/51993187299) روی head `b38d3cef63d3f7578db6e6fc8b7b1105d4df786b` و README اصلاح‌شده Portable: پنج job از پنج job SUCCESS.
- Linux و Windows هرکدام: 388 passed، 65 skipped، 2 warnings. skippedها pass نیستند؛ warning غیرمسدودکننده PyInstaller درباره hidden import اختیاری `psycopg_binary._uuid` باقی است.
- PostgreSQL 16 integration، authenticated Chromium E2E، Tesseract/Poppler OCR smoke برای تصویر/PDF با زبان‌های فارسی/انگلیسی، Docker build و PostgreSQL Compose smoke موفق.
- Windows launcher هنگام اشغال پورت 8000، پورت آزاد 64487 انتخاب کرد؛ EXE خارج از checkout و guided installer smoke موفق؛ 1513/1513 checksum فایل‌های Portable معتبر.
- آزمون هدفمند محلی OCR: 17 passed، 2 skipped؛ compileall موفق. Full pytest محلی به دلیل نبود psycopg هنگام collection قابل تأیید نبود؛ CI PostgreSQL مرجع آزمون یکپارچه است.
- artifactهای دقیق run #1746 در docs/CANDIDATE_149_OCR_WORKER_REVOCABLE_SESSION_2026-12-26.md با ID و SHA ثبت شده‌اند. Artifactهای GitHub در 2027-01-25 منقضی می‌شوند؛ نسخه پایدار در پوشه 05_Final_Handover Dropbox باید نگهداری شود.

## اولویت‌های بعدی توسعه
1. همگام‌سازی دفتر ردیابی نیازمندی‌ها با Candidate149 و شواهد exact CI؛ اعتبارسنج JSON و تعداد مسیرهای source/test در CI حفظ شود.
2. تکمیل runbook چرخش نشست OCR، supervisor restart و رفتار graceful در صورت expiry در میانه job؛ session نامعتبر نباید lease یا نتیجه را ثبت کند.
3. بازبینی مستقل کد روی tenant/session binding، مجوزهای OCR، ACL تابع SECURITY DEFINER و سازگاری migration با پایگاه‌های موجود؛ migration اعمال‌شده تغییر نکند و migration 044 در DBهایی که 045 را دارند backfill نشود.
4. تکمیل UAT دستی فارسی/حقوقی و سنجش کیفیت OCR، سقف ورودی PDF/تصویر، اصلاح انسانی و provenance؛ سپس FTS tenant-scoped و نسخه‌بندی normalization فارسی/عربی را جداگانه طراحی کنید.
5. تکمیل import migration عمومی‌تر از CSV تأمین‌کننده: mapping نسخه‌دار، preview/no-write، row-level rejection، duplicate approval، reconciliation و rollback؛ XLSX و واردسازی قرارداد بدون source mapping معتبر، حدس یا merge خودکار پیاده نشود.
6. تکمیل malware scanning/quarantine قبل از OCR و بهره‌برداری آرشیو؛ تکمیل SSO/MFA، TLS/KMS/secret lifecycle، SBOM/provenance/signing، WORM/off-host audit، backup/restore/DR، monitoring/runbook، accessibility و load/soak برای بیش از 20 شرکت و 500+ کاربر.

## مرز انتشار و درصد
`GO-LIVE = NO-GO`. Portable ویندوز فقط SQLite/loopback و تک‌دستگاهی است؛ OCR engine/worker جداگانه provision می‌شود و در EXE نیست. CI موفق جایگزین UAT حقوقی فارسی، بازبینی امنیت مستقل، آزمون بار سازمانی یا امضای مالک نیست. `overall_progress_percentage = NOT CERTIFIED`؛ تا تصویب WBS وزن‌دار و baseline قابل‌اندازه‌گیری عدد کلی اعلام نشود.


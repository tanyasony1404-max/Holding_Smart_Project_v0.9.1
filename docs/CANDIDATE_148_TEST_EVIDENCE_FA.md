# شواهد آزمون محلی Candidate148 — 2026-12-25

## خط مبنا
- سورس پایه: Candidate145.3، PR #164، Commit پایه `7d0f39b1adcd6ec6c3aa428dd4d00b4d3d4fd754`.
- Candidate148 در این بسته روی سورس بازیابی‌شده اعمال شده است؛ هنوز Commit راه‌دور، PR یا اجرای GitHub Actions مخصوص Candidate148 ندارد.
- هیچ تغییری در شاخه `main` یا migrationهای 001 تا 045 ثبت نشده است.

## آزمون‌های هدفمند با خروج موفق مستقل
| گروه | نتیجه |
|---|---:|
| `tests/test_auth.py` | 16 passed |
| `tests/test_document_ocr_worker.py` | 8 passed |
| `tests/test_migration_runner_policy.py` و `tests/test_release_manifest.py` | 13 passed |
| `tests/test_document_extraction.py`، `tests/test_run_document_ocr_worker.py` و `tests/test_document_reconciler_worker.py` | 16 passed |
| `tests/test_requirement_traceability.py` و `tests/test_standards_register.py` | 21 passed |
| **جمع آزمون‌های هدفمند** | **74 passed** |

گروه‌ها با `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` در فرایندهای مستقل اجرا شدند و هر گروه خروج موفق pytest داشت. این عدد، پوشش هدفمند است و به معنای موفقیت کل مجموعه آزمون نیست.

## کنترل‌های ایستا و تمامیت
- اعتبارسنج ردیابی نیازمندی‌ها: PASS — 28 framework sections، 18 master requirements، 14 UAT scenarios، 18 Candidate/PR records، 14 exact CI evidence records.
- اعتبارسنج استانداردها: PASS — 36 standards، 21 controls، 10 open decisions، 9 release gates.
- Python compileall: PASS.
- JavaScript syntax checks برای `app/static/app.js` و `app/static/contract_assignments.js`: PASS.
- Release manifest سخت‌گیرانه: PASS — 256 فایل.
- بررسی مجدد تمام SHA-256ها: 256/256 PASS.

## محدودیت‌های آزمون
- اجرای یکپارچه کامل در محیط محلی به خروج تمیز فرایند نرسید؛ به‌عنوان قبولی ثبت نشده است.
- `psycopg` در محیط محلی نصب نیست؛ مجموعه آزمون‌های PostgreSQL جمع‌آوری/اجرا نشده‌اند.
- migrationهای 046 و 047، مالکیت تابع، ACLها، RLS و upgrade/restore باید در CI دقیق Candidate148 روی PostgreSQL 16 اجرا و تأیید شوند.
- Candidate148 هنوز در Windows CI اجرا نشده؛ اسکریپت `scripts/run_windows.ps1` فقط در سورس وجود دارد. Portable/Installer قبلی، Candidate145.3 است.
- OCR engine smoke و Chromium E2E، در این نوبت برای Candidate148 دوباره اجرا نشده‌اند؛ شواهد Candidate145.3 نباید به Candidate148 نسبت داده شود.

## وضعیت انتشار
`Candidate148 = LOCAL_SOURCE_AND_TARGETED_TESTS_ONLY`
`GitHub exact-head CI = NOT RUN`
`PostgreSQL 16 Candidate148 = NOT RUN`
`Windows Candidate148 = NOT RUN`
`GO-LIVE = NO-GO`

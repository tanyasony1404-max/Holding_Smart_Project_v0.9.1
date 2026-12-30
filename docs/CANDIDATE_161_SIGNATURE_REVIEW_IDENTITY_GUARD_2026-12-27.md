# Candidate161 — اتصال هویت بازبین امضای قرارداد به نشست PostgreSQL — 2026-12-27

## شکاف کشف‌شده و منشأ
- Migration `021_contract_signature_review_gate.sql` مستقل‌بودن بازبین از ثبت‌کننده امضا و نسخه تأییدشده جاری را کنترل می‌کرد، اما مقدار `reviewed_by` را به هویت احراز‌شده نشست PostgreSQL bind نمی‌کرد.
- Dropbox Paper revision 28 یک ثبت Candidate159 را با migration شماره 048 توصیف می‌کند؛ با این حال باینری آن Candidate159 rev2 و فایل SQL متناظر در سورس بازیابی‌شده Candidate149→Candidate160 موجود نبودند. فایل دقیق یا checksum تاریخی migration ادعاشده در دسترس نبود.
- Candidate161 یک پیاده‌سازی forward-only جدید با نام `048_contract_signature_review_identity_guard.sql` به سورس موجود اضافه می‌کند؛ این کار ادعای بازیابی byte-for-byte نسخه ناموجود Candidate159 نیست.

## تغییر اجرایی
- Trigger موجود `guard_contract_signature_review_insert()` در migration جدید replace می‌شود؛ migrationهای 021 و 047 دست‌نخورده باقی می‌مانند.
- تابع `SECURITY INVOKER` می‌ماند تا RLS جدول `company_memberships` فقط membership کاربر جاری را در اختیار trigger بگذارد.
- هویت کاربر از `holding_private.current_authenticated_user_id()`، شرکت از `holding_private.current_company_id()` و ایمیل canonical از `holding_private.current_authenticated_user_email()` گرفته می‌شود.
- `NEW.company_id` باید با شرکت امضاشده نشست برابر باشد و `reviewed_by` باید با ایمیل حساب فعال همان نشست تطبیق کند؛ مقدار ذخیره‌شده به ایمیل canonical کوچک‌حروف نرمال می‌شود.
- نقش مجاز برای بازبینی امضا فقط `manager` یا `senior_manager` است.
- کنترل‌های قبلی حفظ شده‌اند: قرارداد باید approved و active باشد؛ نسخه باید دقیقاً نسخه جاری و تأییدشده باشد؛ signature باید به همان قرارداد/شرکت/نسخه تعلق داشته باشد؛ ثبت‌کننده نمی‌تواند بازبین همان مدرک باشد؛ قفل ردیف قرارداد نیز حفظ شده است.
- دسترسی اجرای تابع از PUBLIC گرفته شده و فقط به `holding_app` داده شده است؛ trigger با همان نام قبلی دوباره نصب می‌شود.

## آزمون‌های افزوده‌شده
- PostgreSQL integration test اکنون تلاش direct-SQL با manager معتبر و `reviewed_by` جعلی را رد می‌کند.
- direct-SQL با هویت صحیح یک `specialist` نیز به‌دلیل نقش غیرمجاز رد می‌شود.
- direct-SQL manager مجاز با تغییر حروف ایمیل، مقدار `reviewed_by` canonical را ذخیره می‌کند.
- API review عادی برای manager همچنان در همان چرخه تست می‌شود.
- تست کاتالوگ migration تعداد 48 فایل، ترتیب 043 تا 048 و وجود کنترل‌های signed identity/role/ACL را بررسی می‌کند.

## مرزهای آزمون و انتشار
- این محیط Docker و PostgreSQL runtime ارائه نمی‌کند؛ بنابراین migration و direct-SQL PostgreSQL هنوز اجرا نشده‌اند. این تست‌ها به CI PostgreSQL 16 افزوده شده‌اند، اما تا اجرای exact-head نتیجه آنها `NOT_RUN` است.
- اگر پایگاه موجود قبلاً `048_contract_signature_review_identity_guard.sql` را با checksum دیگری ثبت کرده باشد، migration runner باید به‌علت checksum mismatch متوقف شود. پیش از هر upgrade واقعی، `schema_migrations` و checksum پایگاه باید با این فایل مقایسه شوند؛ تغییر/حذف/بازشماره‌گذاری migration اعمال‌شده مجاز نیست.
- Candidate161 هنوز branch/PR/exact-head CI ندارد؛ `main` untouched است. Docker runtime، PostgreSQL16، browser E2E، OCR واقعی حقوقی، Windows Portable، full pytest، UAT، pentest و سازمانی‌سازی SSO/MFA/KMS/backup/DR/load هنوز گیت‌های باز هستند.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED`.

## راستی‌آزمایی محلی Candidate161 — 2026-12-27
- `tests/test_migration_runner_policy.py`: **9 passed**؛ شامل کاتالوگ 48 migration و static contract برای migration048.
- `tests/test_contracts.py` + `tests/test_contract_signatures.py`: **36 passed**؛ regressionهای SQLite/API و archive/signature در محیط محلی سالم ماندند.
- `tests/test_requirement_traceability.py` + `tests/test_standards_register.py` + `tests/test_release_manifest.py`: **26 passed**.
- `compileall` روی `app scripts migrations tests`: موفق.
- Requirement traceability: **32 framework sections، 18 requirements، 14 UAT، 22 candidate/PR records، 16 exact CI evidences** — PASS.
- Standards register: **36 standards، 21 controls، 10 open decisions، 9 release gates** — PASS.
- YAML parse برای workflow و Compose profiles — PASS.
- اجرای direct-SQL test افزوده‌شده در `tests/test_postgres_integration.py` در این محیط انجام نشد؛ Python package `psycopg` و PostgreSQL/Docker runtime حاضر نیستند. این بخش باید در PostgreSQL 16 CI روی exact HEAD اجرا شود.
- مجموع گروه‌های محلی با پایان تمیز در این Candidate: **71 passed** (9 + 36 + 26)؛ این جمع، Full pytest یا PostgreSQL runtime نیست.

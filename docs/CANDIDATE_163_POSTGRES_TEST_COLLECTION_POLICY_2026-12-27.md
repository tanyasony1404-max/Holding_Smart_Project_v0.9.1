# Candidate163 — جمع‌آوری مقاوم تست‌های PostgreSQL — 2026-12-27

## مسئله
ده ماژول تست اختصاصی PostgreSQL در سطح import مستقیماً `psycopg` را بارگذاری می‌کردند، در حالی‌که همه آن‌ها با `pytest.mark.skipif(not is_postgres())` مشخص شده بودند. در محیط SQLite-only و بدون درایور، pytest پیش از اعمال skipif متوقف می‌شد و حتی تست‌های مستقل از PostgreSQL جمع‌آوری نمی‌شدند.

## تغییر
- در هر ده ماژول، ابتدا `pytest` بارگذاری می‌شود و سپس `pytest.importorskip("psycopg", ...)` اجرا می‌شود.
- importهای `psycopg.rows` فقط پس از موفقیت guard انجام می‌شوند.
- وقتی psycopg نصب باشد و CI به PostgreSQL متصل شود، ماژول‌ها مانند قبل collect و اجرا می‌شوند؛ Candidate163 منطق یا معیارهای تست SQL را حذف یا تضعیف نمی‌کند.
- تست AST جدید `tests/test_pg_collection_policy.py` تضمین می‌کند هیچ ماژول `test_postgres*.py` به import بدون guard برنگردد.

## شواهد و محدودیت‌ها
- پیش از اصلاح: full pytest در collection با 10 خطای `ModuleNotFoundError: psycopg` متوقف می‌شد.
- پس از اعمال guard، اجرای full pytest وارد مرحله آزمون‌ها شد و پیش از اجرای تست‌های عادی 10 خطای import دیگر نداشت؛ خروجی verbose در آن اجرای اولیه 448 مورد و 11 skip را نشان داد، اما روی یک تست تجاری زمان‌بر timeout شد. پس از افزودن تست مستقل policy، اجرای نهایی `pytest --collect-only -vv` با exit code صفر، **449 تست collected** را در 1.81 ثانیه گزارش کرد. گروه هدفمند هفت‌ماژولی شامل policy/integrity/documents/migration/traceability/standards/release-manifest برابر **66 passed** شد. full suite کامل نشده و PASS کامل محسوب نمی‌شود.
- نصب `psycopg[binary]` در محیط فعلی به علت عدم دسترسی شبکه انجام نشد. Docker و PostgreSQL محلی نیز در دسترس نبودند.
- تست‌های SQLite-only منتخب، policy جدید و validators باید به‌صورت مستقل اجرا شوند. PostgreSQL 16، browser E2E، OCR runtime، Windows Portable و exact-head CI همچنان تأیید نشده‌اند.

## وضعیت انتشار
Candidate163 local-only است؛ GitHub branch/PR/exact-head CI ندارد و `main` untouched است. `GO-LIVE = NO-GO`. Overall percentage تا تصویب WBS وزن‌دار و baseline قابل‌اندازه‌گیری `NOT CERTIFIED` می‌ماند.

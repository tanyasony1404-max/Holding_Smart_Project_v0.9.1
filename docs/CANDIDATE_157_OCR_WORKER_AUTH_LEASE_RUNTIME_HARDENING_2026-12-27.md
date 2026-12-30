# Candidate157 — اصلاح رفتار نشست، lease و محیط اجرای OCR Worker — 2026-12-27

## مبنای بازیابی

این candidate از سورس رسمی Candidate149 بازیابی‌شده از GitHub Actions run #1749 ساخته شده است؛ artifact سورس با شناسه `17928619792` و HEAD مرجع `bb10a6aa69298372573e50f620134c2e968045c9` بوده است. Candidate150 تا Candidate156 در Candidate149 ادغام نشده بودند؛ بنابراین تغییرهای محلی آن بازسازی کامل زنجیره قبلی تلقی نمی‌شوند و این candidate باید مستقل از آن سوابق ارزیابی شود.

## تغییرهای برنامه و امنیت

- نتیجه رد نشست HTTP 401 با status=`auth_lost` از رد مجوز نقش HTTP 403 با status=`access_denied` جدا شده است. این دو مسیر نباید به‌عنوان خطای OCR در ledger ثبت شوند؛ CLI به‌ترتیب کد خروج 3 و 5 می‌دهد.
- lease از دست‌رفته/منقضی (HTTP 409) با status=`stale` گزارش می‌شود. در اجرای `--once` کد خروج 4 می‌دهد؛ در حالت polling، Worker با فاصله `--poll-seconds` مکث کرده و سپس صف را دوباره بررسی می‌کند. این رفتار با یک regression آزمون شده است.
- Worker نشست را یا از env مستقیم یا از فایل secret می‌خواند؛ هر دو هم‌زمان مجاز نیستند. فایل باید مسیر absolute، فایل regular غیر symlink، UTF-8 معتبر و 1 تا 4096 بایت باشد. در POSIX مجوز آن دقیقاً 0400 است. محتوا در log چاپ نمی‌شود و فایل فقط در startup خوانده می‌شود؛ rotation نیازمند restart کنترل‌شده است.
- `Dockerfile.ocr-worker` و `compose.ocr-worker.yaml` یک پروفایل اختیاری و جداگانه اضافه می‌کنند: کاربر غیرریشه UID/GID 10001، root filesystem فقط‌خواندنی، tmpfs محدود 256 MiB با `noexec,nosuid,mode=1777`، حذف همه capabilityها، `no-new-privileges`, سقف 64 PID، سقف پیش‌فرض 1 GiB RAM و 1 CPU، init و مهلت توقف 30 ثانیه. volume اسناد فقط‌خواندنی است و نشست از secret file تأمین می‌شود. کلید `HOLDING_RLS_SECRET` و کلید رمزگذاری اسناد نیز به کانتینر داده می‌شوند؛ بدون کلید RLS، احراز هویت و context امضاشده در PostgreSQL ممکن نیست.
- `scripts/validate_ocr_worker_runtime.py` وضعیت مؤثر kernel/runtime را از `/proc` و cgroup v2 می‌خواند؛ علاوه بر نوع واقعی tmpfs، اندازه، mode، mount flags، UID، CapEff، NoNewPrivs، mount ریشه و resource limits، نوشتن واقعی یک فایل موقت را در مسیر tmp آزمایش و فایل probe را حذف می‌کند.
- Linux CI یک گیت runtime مستقل دارد: Compose config، build، اجرای validator داخل کانتینر و آزمون رد نشست نامعتبر با exit code 3 و عدم افشای متن token در log. این workflow هنوز روی Candidate157 اجرا نشده است.

## آزمون‌های محلی Candidate157

- مجموعه هدفمند OCR Worker/CLI/Compose validator/document extraction و سه regression گیت بایگانی قرارداد: **57 passed** در 12.15 ثانیه.
- امور بازرگانی: **26 passed** در 18.01 ثانیه.
- گردش‌کار: **29 passed** در 17.10 ثانیه.
- داشبورد، ساختار دید و فرم‌های async بازرگانی: **34 passed** در 2.28 ثانیه.
- در مجموع گروه‌های جداگانه ثبت‌شده: **146 passed**؛ این شمارش یک اجرای یکپارچه کامل نیست.
- `compileall` روی `app`, `scripts`, `migrations`, `tests`، validator نیازمندی‌ها، validator استانداردها و YAML parsing برای Compose اصلی، Compose OCR و workflow موفق شدند.
- آزمون سه‌گانه بایگانی قرارداد تأیید کرد که بایگانی پیش از تأیید مراحل نسخه جاری و بررسی امضا مسدود است؛ status دست‌کاری‌شده یا تأیید نسخه قبلی این گیت را دور نمی‌زند.
- Full pytest اجرا نشده است؛ بسته فعلی محیط فاقد `psycopg` در collection آزمون‌های PostgreSQL است. Docker CLI نیز در محیط فعلی حاضر نیست؛ پس image build و runtime واقعی Candidate157 هنوز اثبات نشده‌اند.
- اجرای validator روی محیط فعلی خود ChatGPT عمداً PASS نیست: UID=0، CapEff غیرصفر، NoNewPrivs=0، root mount قابل‌نوشتن و `/tmp` خارج از tmpfs مورد انتظار است. این گزارش وضعیت محیط توسعه فعلی را نشان می‌دهد، نه Docker image هدف.

## وضعیت یکپارچگی و انتشار

این candidate در حال حاضر local-only است؛ GitHub branch، PR، commit و exact-head CI برای آن ساخته نشده‌اند و `main` تغییر نکرده است. Candidate149 PR #168 / run #1749 آخرین مرجع CI دقیق تأییدشده باقی می‌ماند. بسته Source-only Candidate157 پس از نهایی‌شدن manifest و آزمون‌ها جداگانه تولید می‌شود؛ Windows Portable جدیدی برای این candidate ادعا نمی‌شود.

گیت‌های باز شامل اجرای CI روی همان HEAD، Docker Compose واقعی، PostgreSQL 16، browser E2E، OCR واقعی فارسی/حقوقی با معیار پذیرش انسانی، malware scanning/quarantine، secret-manager و rotation عملیاتی، SSO/MFA/TLS/KMS، SBOM/signing، audit مستقل، backup/restore/DR، load/soak برای بیش از 20 شرکت و 500+ کاربر، دسترس‌پذیری و UAT است.

`GO-LIVE = NO-GO`; overall progress remains `NOT CERTIFIED` until the owners approve a weighted WBS and baseline.

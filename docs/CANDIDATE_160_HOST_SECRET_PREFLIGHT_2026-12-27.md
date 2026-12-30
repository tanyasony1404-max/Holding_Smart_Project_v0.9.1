# Candidate160 — پیش‌بررسی میزبان Secret فایل‌محور OCR Worker — 2026-12-27

## شکاف کشف‌شده

Candidate158 مالکیت و mode فایل secret را داخل Worker و در یک دستور `stat` در CI کنترل می‌کرد، اما برای اپراتور محلی ابزار مستقل و قابل‌حملِ قابل‌آزمون جهت اعتبارسنجی پیش از `docker compose config/build/run` نداشت. خطای مالکیت، گروه، parent directory، فایل symlink یا محتوای غیرمجاز ممکن بود تا زمان startup کانتینر پنهان بماند.

## تغییر اجرایی

- ابزار جدید `scripts/validate_ocr_worker_secret.py` فایل میزبان را با `O_NOFOLLOW`، `O_NONBLOCK` و `fstat` بررسی می‌کند.
- مسیر باید absolute باشد؛ مؤلفه‌های مسیر نباید symlink باشند؛ parent directory نباید group/world writable باشد.
- فایل باید regular و بین 1 تا 4096 بایت باشد، UID/GID پیش‌فرض `10001:10001`، mode دقیق `0400` و محتوای UTF-8 بدون whitespace/control character داشته باشد.
- descriptor قبل و بعد از خواندن با `fstat` مقایسه می‌شود تا تغییر اندازه/مالکیت/mode/timestamp در زمان خواندن fail-closed شود.
- خروجی CLI فقط path، UID، GID، mode، اندازه و کد خطا را نمایش می‌دهد؛ token هرگز چاپ یا در JSON درج نمی‌شود.
- Linux CI پس از `chown/chmod` ابزار جدید را با UID/GID مورد انتظار اجرا می‌کند.
- README قبل از اجرای Compose دستور preflight را نشان می‌دهد.

## آزمون‌های اجراشده

- `tests/test_validate_ocr_worker_secret.py`: **14 passed**.
- آزمون‌ها مسیر نسبی، symlink نهایی و والد، FIFO، دایرکتوری، والد قابل‌نوشتن توسط گروه/همه، UID/GID اشتباه، mode ناامن، فایل خالی/بزرگ، UTF-8 نامعتبر و whitespace/control character را رد می‌کنند.
- آزمون‌های قبلی Candidate158 برای CLI/Compose جداگانه: **39 passed**.
- اجرای مجدد تمام مجموعه چندحوزه‌ای به‌علت محدودیت زمانی محیط timeout شد؛ Full pytest و جمع کل یکپارچه ادعا نمی‌شود.

## وضعیت یکپارچگی و انتشار

- مبنای کد Candidate158 سورس محلی replay شده از artifact رسمی Candidate149 CI #1749 است؛ این تغییر یک Candidate160 local-only است.
- Manifest پس از افزودن ابزار و تست باید دوباره ساخته شود؛ Candidate160 هنوز GitHub branch/PR/exact-head CI ندارد.
- Docker CLI/Engine و `psycopg` در محیط فعلی حاضر نیستند؛ اجرای واقعی Compose/PostgreSQL، browser E2E، OCR واقعی و Windows Portable هم‌HEAD تأیید نشده‌اند.
- `GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED`.

## رابطه با Candidate159 ثبت‌شده در checkpoint

Dropbox Paper در Revision 28 یک ثبت Candidate159 rev2 شامل اشاره به migration 048 و بسته‌ای با SHA-256 متفاوت دارد؛ اما باینری متناظر با آن SHA در Dropbox، Library یا container فعال این نوبت پیدا نشد و محتوای migration 048 نیز در سورس بازیابی‌شده Candidate158 وجود ندارد. Candidate160 عمداً آن migration یا تغییرات ناشناخته را جعل/بازسازی نمی‌کند؛ بر پایه Candidate158 موجود ساخته شده و باید جداگانه reconcile شود.

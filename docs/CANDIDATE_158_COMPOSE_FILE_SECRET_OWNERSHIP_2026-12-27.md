# Candidate158 — کنترل مالکیت Secret فایل‌محور و راهنمای چرخش OCR Worker — 2026-12-27

## مسئله کشف‌شده

بازبینی دوباره Compose profile نشان داد که در secret با منبع `file`، Docker Compose فایل host را با bind mount متصل می‌کند و `uid`، `gid` و `mode` در long syntax را اعمال نمی‌کند. بنابراین وجود این سه فیلد در Compose نباید به‌عنوان کنترل واقعی مالکیت یا مجوز تلقی شود. مستند رسمی Docker این محدودیت را تصریح می‌کند: https://docs.docker.com/reference/compose-file/services/#secrets و https://docs.docker.com/compose/how-tos/use-secrets/ .

## اصلاحات

- فیلدهای گمراه‌کننده `uid`، `gid` و `mode` از secret mount در `compose.ocr-worker.yaml` حذف شدند؛ توضیح داخل فایل می‌گوید source از نوع file است و فایل میزبان باید آماده شود.
- CLI اکنون descriptor را با `O_NONBLOCK` (در صورت پشتیبانی پلتفرم) باز می‌کند تا مسیر FIFO موجب بلوکه‌شدن startup نشود؛ سپس regular file بودن را از `fstat` تأیید می‌کند.
- روی POSIX، مالک فایل باید دقیقاً UID مؤثر پردازش Worker باشد؛ mode دقیق 0400 نیز همچنان الزامی است. symlink نهایی با `O_NOFOLLOW` رد می‌شود. این کنترل در داخل کانتینر روی UID 10001 بررسی می‌شود.
- Linux CI پس از `chown` و `chmod`، مقدار واقعی host file را با `stat` به‌صورت `10001:10001:400` کنترل می‌کند.
- تست منفی FIFO و mismatch مالکیت افزوده شد؛ Compose policy test نیز اطمینان می‌دهد ادعای غلط uid/gid/mode برای file source برنگردد.
- README اکنون محدودیت فایل‌محور Compose و ترتیب rotation را مستند می‌کند: ساخت نشست جدید، ایجاد فایل جدید محافظت‌شده، تغییر مسیر host، `--force-recreate`، اعتبارسنجی، لغو نشست قدیمی و حذف امن فایل قبلی.

## آزمون‌های اجراشده در Candidate158

- `tests/test_run_document_ocr_worker.py` و `tests/test_ocr_worker_compose_profile.py`: **39 passed**.
- `tests/test_document_ocr_worker.py` و `tests/test_document_extraction.py`: **17 passed**.
- مجموع چهار ماژول هدفمند اجراشده: **56 passed**.
- آزمون گسترده‌تر شامل contract/signature/commercial/workflow نیز آغاز شد اما کل command به timeout محیط رسید؛ هیچ نتیجه نهایی برای آن مجموعه اعلام نمی‌شود.
- Docker CLI/Engine موجود نیست؛ image/Compose runtime واقعی Candidate158 هنوز اجرا نشده است.

## وضعیت یکپارچگی و انتشار

- Candidate158 بر پایه snapshot سورس Candidate157 است که از artifact رسمی Candidate149 CI #1749 بازیابی شده بود؛ ادعای ادغام patchهای گم‌شده Candidate150–156 وجود ندارد.
- این تغییرات هنوز branch/PR/exact-head CI روی GitHub ندارند. `main` untouched است و Candidate149 PR #168 / CI #1749 تنها مبنای CI معتبر قبلی باقی می‌ماند.
- `GO-LIVE = NO-GO`; overall progress remains `NOT CERTIFIED`.

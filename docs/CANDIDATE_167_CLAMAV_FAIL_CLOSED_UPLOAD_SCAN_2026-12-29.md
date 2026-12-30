# Candidate167 — اسکن بدافزار ورودی اسناد با ClamAV و توقف fail-closed — 2026-12-29

## شکاف و دامنه
Candidate166 ساختار OOXML را برای DOCX/XLSX کنترل می‌کرد، اما این کنترل آنتی‌ویروس نبود. فایل از نظر ساختار معتبر می‌توانست همچنان payload مخرب داشته باشد. Candidate167 یک adapter مستقل ClamD اضافه می‌کند و پیش از ایجاد write intent/ذخیره رمزگذاری‌شده، محتوا را به daemon خصوصی می‌فرستد.

## پیاده‌سازی
- ماژول `app/malware_scan.py` از پروتکل NUL-framed `zINSTREAM` استفاده می‌کند و payload را در chunkهای 64 KiB از حافظه می‌فرستد؛ فایل موقت یا کپی دائمی ایجاد نمی‌شود.
- نتیجه `OK` پذیرفته می‌شود؛ `FOUND` یک تشخیص امنیتی است؛ هر پاسخ نامعتبر، timeout، قطع اتصال، خطای daemon یا تنظیمات نامعتبر fail-closed است.
- حالت `required` در محیط production/staging پیش‌فرض و اجباری است. حالت `disabled` فقط برای development/test/local مجاز است؛ در production صریحاً رد می‌شود.
- اسکن در آپلود تکی، exact-duplicate preflight، batch، هر فایل استخراج‌شده از ZIP archive، و تولید DOCX/PDF اجرا می‌شود. در batch و archive، تمام محتوای پذیرفته‌شده پیش از اولین persist اسکن می‌شود.
- فایل آلوده با HTTP 422 رد می‌شود؛ اگر daemon در دسترس نباشد، HTTP 503 بازمی‌گردد. در هر دو حالت سند، encrypted object و write intent ایجاد نمی‌شود.
- Audit append-only فقط hash، نام sanitized، اندازه، نتیجه و وضعیت نگهداری را ثبت می‌کند. بایت‌های آلوده برای جلوگیری از نگهداری payload خطرناک ذخیره نمی‌شوند؛ این «قرنطینه منطقی/رد قابل‌ممیزی» است، نه vault نگهداری فایل آلوده. سامانه quarantine vault جداگانه ادعا نمی‌کند.
- Compose سرویس خصوصی `clamav` را بدون publish کردن port راه‌اندازی می‌کند؛ API از شبکه داخلی Compose به `clamav:3310` وصل می‌شود. Signature database در volume مستقل باقی می‌ماند.

## آزمون‌ها
- تست fake-daemon پروتکل INSTREAM، framing، chunking، verdict پاک، FOUND، daemon ERROR و connection failure را بررسی می‌کند.
- تست API ثابت می‌کند فایل آلوده در آپلود تکی، batch و archive قبل از write intent/persist مسدود و audit می‌شود.
- تست availability ثابت می‌کند نبود daemon در حالت required به HTTP 503 منجر می‌شود و هیچ فایل یا write intentی ذخیره نمی‌شود.
- تست generator ثابت می‌کند تولید DOCX/PDF از همان scanner مشترک عبور می‌کند.
- آزمون ترکیبی 10 ماژول هدفمند با exit code صفر: **131 passed، 3 skipped، 2 warnings** در 28.05 ثانیه. `pytest --collect-only`: **478 tests collected in 1.04s**. سه Skip به نبود `arabic-reshaper` در دو آزمون PDF واقعی و یک ماژول PDF مربوط‌اند؛ Warningها از ZIP fixtureهای عمدی duplicate هستند. Full pytest یکپارچه اجرا نشده است؛ نتیجه بالا فقط همین گروه‌های هدفمند را پوشش می‌دهد.
- Requirement validator PASS: 38 framework sections، 18 requirements، 17 UAT، 28 candidate/PR records و 16 CI evidences. Standards validator PASS: 36 standards، 21 controls، 10 open decisions، 9 release gates. `compileall`، JSON/YAML و Manifest verify PASS؛ Manifest شامل 281 فایل است.
- این تست‌ها fake ClamD peer را به‌کار می‌برند و اجرای موتور رسمی ClamAV، EICAR رسمی، Docker runtime یا PostgreSQL را ثابت نمی‌کنند.

## مرزهای اعتماد و محدودیت‌ها
- پورت TCP ClamD احراز هویت یا رمزنگاری داخلی ندارد؛ بنابراین فقط روی شبکه خصوصی Compose استفاده می‌شود و نباید به host/public network publish شود.
- تصویر ClamAV به RAM قابل توجه نیاز دارد؛ راهنمای رسمی 3 GiB حداقل و 4 GiB مقدار ترجیحی را ذکر می‌کند. ظرفیت میزبان باید با API/PostgreSQL و بار هم‌زمان جمع‌بندی شود.
- Compose در این Candidate پیکربندی و اتصال را فراهم می‌کند، اما اجرای Docker و engine واقعی در این runtime تأیید نشده است. به‌روزرسانی FreshClam، سلامت signature DB، EICAR رسمی، false positive، load/soak و تست failover daemon در محیط استقرار باز هستند.
- Full pytest یکپارچه اجرا نشده است؛ فقط گروه‌های هدفمند فوق با پایان تمیز PASS هستند. PostgreSQL16، Docker واقعی، Browser E2E، OCR فارسی، Windows Portable/installer، ClamAV engine واقعی و UAT عملیاتی روی این HEAD اجرا نشده‌اند.
- اسکن یک مرحله دفاعی است و جایگزین اعتبارسنجی MIME/OOXML، sandbox، بررسی انسانی، DLP یا آزمون امنیت مستقل نیست.

`GO-LIVE = NO-GO`; overall progress `NOT CERTIFIED` تا تصویب WBS وزن‌دار و بسته‌شدن گیت‌های انتشار.

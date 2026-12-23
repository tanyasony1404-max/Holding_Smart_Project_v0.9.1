# راهنمای پشتیبان‌گیری و بازیابی — Holding Smart Candidate142

## محدوده

این راهنما برای Portable محلی Candidate142 با SQLite است. در این نسخه فایل اصلی CSV و ردیف‌های پیش‌نمایش واردسازی با کلید سند رمزگذاری می‌شوند و بخشی از پایگاه داده هستند.

## مواردی که باید حفظ شوند

پوشهٔ دادهٔ محلی:

`%LOCALAPPDATA%\HoldingSmart\`

از کل پوشه پشتیبان بگیرید؛ حذف یا جاگذاشتن فایل‌های کلید، پشتیبان را ناقص می‌کند. به‌ویژه این موارد باید در کنار دیتابیس و فایل‌های سند باقی بمانند:
- پایگاه دادهٔ SQLite
- مخزن فایل‌های سند
- `document-key.secret`
- `local-rls.secret`
- تنظیمات محلی و metadata مربوط

## Backup

1. پنجرهٔ PowerShell اجرای Holding Smart را فعال نگه دارید تا مطمئن شوید کدام پردازه سرویس را اجرا می‌کند.
2. با `Ctrl+C` برنامه را متوقف کنید.
3. اطمینان حاصل کنید پردازه خاتمه یافته و فایل دیتابیس دیگر باز نیست.
4. کل پوشهٔ `%LOCALAPPDATA%\HoldingSmart\` را به مقصد پشتیبان امن و دارای دسترسی محدود کپی کنید.
5. از پوشهٔ مقصد یک فایل checksum بسازید و آن را جداگانه نگه دارید.
6. پشتیبان را در محل رمزگذاری‌شده، جدا از دستگاه اصلی نگه دارید.

نمونهٔ محلی PowerShell:

```powershell
$source = Join-Path $env:LOCALAPPDATA 'HoldingSmart'
$destination = 'D:\SecureBackups\HoldingSmart-Candidate142-Backup'
Copy-Item -LiteralPath $source -Destination $destination -Recurse
Get-ChildItem -LiteralPath $destination -File -Recurse |
  Get-FileHash -Algorithm SHA256 |
  Export-Csv (Join-Path $destination 'SHA256SUMS.csv') -NoTypeInformation -Encoding UTF8
```

مقصد نمونه را به دیسک یا محل پشتیبان واقعی و امن تغییر دهید. فایل checksum را درون پوشهٔ منبع یا پوشهٔ در حال کپی تولید نکنید.

## Restore

1. برنامه را متوقف کنید.
2. پوشهٔ دادهٔ فعلی را به‌عنوان snapshot اضطراری جداگانه تغییر نام دهید؛ آن را حذف نکنید.
3. پوشهٔ پشتیبان را به `%LOCALAPPDATA%\HoldingSmart\` بازگردانید.
4. checksum فایل‌ها را با manifest همان پشتیبان مقایسه کنید.
5. مطمئن شوید `document-key.secret` و `local-rls.secret` متعلق به همان نسخهٔ پشتیبان هستند.
6. برنامه را اجرا کنید و ورود، داشبورد، فهرست قراردادها، اسناد و batch واردسازی را با دادهٔ آزمایشی کنترل کنید.
7. فایل اصلی یک batch CSV را از رابط مجاز دریافت و بررسی کنید که decrypt و hash با منبع ثبت‌شده مطابقت دارد.

## بازیابی و کلیدها

فایل `document-key.secret` برای رمزگشایی فایل‌های اسناد، فایل‌های CSV اصلی و payload ردیف‌های واردسازی لازم است. جایگزینی آن با کلید تازه، داده‌های قبلی را رمزگشایی نمی‌کند. کلیدها را در Git، ایمیل یا پوشهٔ اشتراکی قرار ندهید.

## محدودیت سروری

این Candidate142 Portable شامل استقرار عملیاتی PostgreSQL، برنامه زمان‌بندی Backup، off-site replica، PITR یا اجرای آزمون Disaster Recovery سازمانی نیست. برای محیط چندشرکتی، روش Backup/Restore PostgreSQL، مدیریت کلید مرکزی، RPO/RTO، نسخه‌های جداگانه و آزمون بازیابی باید به‌طور مستقل طراحی، پیکربندی و آزموده شوند. صرفاً اجرای CI PostgreSQL معادل اثبات DR عملیاتی نیست.
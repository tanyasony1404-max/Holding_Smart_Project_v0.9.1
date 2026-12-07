# Holding Smart v0.9.1 — گزارش تحویل و بسته نهایی

تاریخ بازبینی: 2026-12-08

## مرجع نسخه

- مخزن: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1
- شاخه: `main`
- commit مبنای سورس: `bcd7641df2599b519567812316e9d578a46e7210`
- PR #11، زنجیره ممیزی: https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/pull/11
- اجرای CI روی دقیقاً commit مبنا: #47908218230 — https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/47908218230
- نتیجه CI: موفق در Linux/SQLite/Docker، Windows smoke/portable و PostgreSQL 16 integration.

## نتیجه کنترل کیفیت

- Linux: 52 passed، 5 skipped، 1 warning.
- Windows: 52 passed، 5 skipped، 1 warning.
- PostgreSQL 16 integration و مسیر backup/restore رمزنگاری‌شده: موفق.
- Docker Compose health smoke و بررسی runtime DB role یعنی `holding_app`: موفق.
- Windows portable executable روی runner اجرا شد و health احرازشده، داشبورد، API و SQLite را گذراند.
- سورس: 67/67 فایل manifest معتبر.
- Windows portable: 969/969 فایل manifest معتبر.
- آزمون محلی مستقل: 52 passed و smoke احرازشده ثبت قرارداد/تأمین‌کننده/ممیزی موفق.

## Artifactهای GitHub Actions

| بسته | Artifact ID | تاریخ انقضا |
|---|---:|---|
| Windows portable | 16099782585 | 2027-01-06 |
| Source bundle | 16099266890 | 2027-01-06 |
| Source manifest | 16100010457 | 2027-01-06 |

## SHA-256 بسته‌های تحویلی

| فایل | SHA-256 |
|---|---|
| `HoldingSmart_Source_0.9.1.zip` | `c61587545c3d6129b9f039077b9ebd4a4b7a8646dfd0af7d033fad8b29e4e27d` |
| `HoldingSmart_Windows_Portable_0.9.1.zip` | `4c210ea3542dcc72d7dc3a1109aa69849492628cc4716f5ddbe7e679774dbfbe` |
| `HoldingSmart_Final_Delivery_0.9.1_2026-12-07.zip` | `d60c61209bfb93596bce8d23d78ade2a4c30dd71c8c091ba4cadd7b2b0d88f0d` |

بسته نهایی شامل سورس، برنامه portable، راهنمای Windows، گزارش‌ها و manifestهای سطح فایل/بسته است. ZIP و manifest سطح بسته بررسی شدند؛ هر 7 ورودی manifest با SHA-256 منطبق بود.

## راه‌اندازی Windows portable

1. ZIP را به‌طور کامل در پوشه‌ای محلی استخراج کنید؛ EXE را از داخل آرشیو اجرا نکنید.
2. در PowerShell داخل پوشه استخراج‌شده اجرا کنید:
   ```powershell
   .\Provision-First-User.ps1
   .\Start-HoldingSmart.ps1
   ```
3. اطلاعات حساب مدیر اولیه را در prompt وارد کنید؛ گذرواژه را در command line ننویسید.
4. به `http://127.0.0.1:8000/` بروید و وارد شوید. برای توقف، Ctrl+C را در همان PowerShell بزنید.
5. پایگاه محلی، اسناد و اسرار در `%LOCALAPPDATA%\HoldingSmart\` نگهداری می‌شوند. فایل‌های پشتیبان و کلیدهای رمزنگاری باید جداگانه حفاظت شوند.

## مرز تحویل و عدم ادعای تولید

بسته Windows نسخه تک‌دستگاهی SQLite و صرفاً برای توسعه/نمایش است؛ سرویس Windows، MSI، code signing، TLS، SSO/MFA یا پایگاه چندکاربره PostgreSQL نصب نمی‌کند. خود بسته روی رایانه کاربر نصب یا اجرا نشده است؛ اجرای تأییدشده مربوط به runner ویندوز CI و محیط ایزوله محلی این بررسی است.

PostgreSQL/Compose در CI تست شده اما در زیرساخت واقعی سازمان deploy نشده است. حفاظت شاخه main، ذخیره WORM/off-site ممیزی و checkpoint مستقل، TLS و مدیریت اسرار، SSO/MFA، backup زمان‌بندی‌شده و تمرین DR، بازبینی امنیتی و تست نفوذ، E2E مرورگر، Windows service/MSI/code signing و آزمون بار 500+ کاربر، پیش‌نیازهای باقی‌مانده‌اند. انبارداری نیز در حال حاضر دفتر/نمای پایه است، نه سامانه کامل کنترل موجودی.

به‌روزرسانی این گزارش، هیچ‌یک از این گیت‌ها را به‌صورت ضمنی تکمیل‌شده تلقی نمی‌کند. مرجع تفصیلی وضعیت و محدودیت‌ها در `docs/PROJECT_CHECKPOINT.md` و `docs/SECURITY_AND_RELEASE_GATES.md` نگهداری می‌شود.

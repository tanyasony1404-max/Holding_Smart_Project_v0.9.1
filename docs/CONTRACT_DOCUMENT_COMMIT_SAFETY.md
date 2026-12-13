# ایمنی commit برای ذخیره‌سازی اسناد قرارداد

## مسئله

فایل‌های قرارداد با AES-256-GCM در مخزن فایل نوشته می‌شوند و metadata، SHA-256 و رویداد ممیزی در پایگاه داده ثبت می‌شوند. فایل‌سیستم و پایگاه داده یک تراکنش توزیع‌شده مشترک ندارند؛ بنابراین ترتیب نوشتن و رفتار هنگام شکست commit باید صریح باشد.

## قرارداد اجرایی فعلی

در مسیرهای زیر، فایل رمزگذاری‌شده ابتدا با نام تصادفی و از طریق فایل موقت هم‌پوشان/اتمی نوشته می‌شود:

- `POST /api/contracts/{contract_id}/documents`
- `POST /api/contracts/{contract_id}/documents/generate-docx`
- `POST /api/contracts/{contract_id}/documents/generate-pdf`

در هر سه مسیر، ثبت metadata و audit event در یک بلوک cleanup قرار دارند و اکنون `db.commit()` نیز قبل از خروج از همان بلوک اجرا می‌شود. اگر insert، audit، خواندن metadata یا commit شکست بخورد، فایل تازه‌نوشته‌شده حذف می‌شود و خطا به لایه API بازمی‌گردد. اگر commit موفق شود، مسیر خروج عادی فایل را حفظ می‌کند.

## حدود تضمین

این روش جلوی orphan متداول در خطاهای قابل مشاهده‌ی تراکنش را می‌گیرد؛ اما filesystem و database هنوز اتمیِ مشترک نیستند. قطع برق/فرایند دقیقاً بین جایگزینی فایل و ثبت metadata، خرابی ذخیره‌ساز، یا حذف فایل پس از commit ناموفق/مبهم می‌تواند نیازمند reconciliation باشد. برای تضمین قوی‌تر، مرحله بعد باید یک جدول document-write intent/outbox، وضعیت‌های pending/committed، job بازیابی، و اسکن دوره‌ای orphan/missing-object طراحی کند؛ تا پیش از آن این مرز باید در runbook عملیاتی لحاظ شود.

## آزمون

آزمون `test_document_upload_commit_failure_removes_encrypted_orphan` خطای شبیه‌سازی‌شده هنگام commit را اعمال می‌کند و سه شرط را می‌سنجد: پاسخ خطای API، عدم درج metadata و حذف فایل رمزگذاری‌شده. آزمون‌های عادی upload/list/download، رمزنگاری و کنترل tenant نیز کنار آن اجرا می‌شوند.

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


## Candidate 076 — expanded regression coverage

The R9 Candidate 076 change adds route-level failure-injection tests for generated DOCX and PDF documents. The tests exercise published-template creation, the real generation route, encrypted object write, metadata insert, simulated COMMIT failure, and cleanup. They assert HTTP 500, no committed metadata row, and no remaining encrypted object. These tests are part of CI run #908, which completed successfully on Linux, PostgreSQL 16, and Windows, including portable EXE smoke outside the source checkout.

## Candidate 075-A — durable intent ledger foundation (not yet wired to document routes)

A separate candidate branch now introduces migration 036, the SQLite equivalent, a tenant-scoped `document_write_intents` ledger, forward-only state-transition rules, a nullable metadata `intent_id` link, and state helper functions. This first slice is database and state-machine infrastructure only. It does **not** yet change upload/DOCX/PDF route persistence and does not provide a reconciliation worker. Until the follow-on slice wires all three routes and tests crash/ambiguous-COMMIT recovery, the original filesystem/database atomicity limitation remains.


## Candidate 075-B — API write-intent integration

The upload, DOCX and PDF write routes now use the same durable intent path. The implementation commits PREPARED before object creation, claims a lease, creates encrypted objects without overwriting an existing key, verifies AES-GCM plaintext and ciphertext hashes, records OBJECT_WRITTEN, then commits metadata + audit + COMMITTED atomically. Metadata is linked to the intent; PostgreSQL and SQLite reject mismatched intent references. Lease-owner fencing prevents a stale worker from advancing state after ownership has moved.

When final COMMIT acknowledgement is ambiguous, the route reads the intent on a fresh connection. A committed result is replayed; otherwise the object is retained and the API returns HTTP 503 so the same Idempotency-Key can resume. It does not delete the encrypted object in this case.

**Not yet complete:** no scheduled reconciler, cleanup worker, grace-period policy, object-store adapter, or full crash/restart fault matrix exists. Clients should send a stable Idempotency-Key for retryable document writes. Candidate 075-B is not a production release; GO-LIVE remains NO-GO.


## Candidate 075-C — supervisor-triggered reconciliation

A bounded tenant-scoped API endpoint is added for a senior manager of the company: `POST /api/companies/{company_id}/document-write-intents/reconcile?limit=N` (N=1..100). It claims pending PREPARED/OBJECT_WRITTEN intents using the existing lease primitive, verifies the encrypted object and hashes, resumes a valid object through metadata + audit + COMMITTED in one transaction, leaves PREPARED intents without an object available for client retry, quarantines missing/mismatched OBJECT_WRITTEN objects, and marks changed/archived contract versions CLEANUP_PENDING.

The operation never deletes encrypted objects. CLEANUP_PENDING and QUARANTINED require a separate reviewed retention process. This is a manually triggered API; no scheduled worker, monitoring/alerting or cleanup service is included yet. Production must keep authentication enabled and PostgreSQL tenant RLS in force.

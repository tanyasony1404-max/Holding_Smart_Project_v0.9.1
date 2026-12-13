# سابقه غیرقابل‌تغییر تأیید قرارداد

## هدف
تصمیم حقوقی، مالی و مدیر ارشد بخشی از سابقه حاکمیتی قرارداد است. تغییر متن یک تصمیم قدیمی یا حذف آن، امکان بازسازی اینکه چه کسی و در چه مرحله‌ای چه تصمیمی ثبت کرده است را از بین می‌برد.

## رفتار پیاده‌سازی
- رکوردهای contract_approvals پس از درج قابل ویرایش یا حذف نیستند.
- در SQLite دو trigger تغییر و حذف را با خطای «contract approval history is immutable» رد می‌کنند.
- در PostgreSQL، migration شماره 035 همین دو trigger را ایجاد می‌کند و مجوزهای UPDATE و DELETE را از نقش اجرایی holding_app می‌گیرد.
- نقش اجرایی همچنان می‌تواند سابقه مجاز همان شرکت را بخواند و از API تصمیم‌های جدید را ثبت کند.
- تلاش برای اصلاح یک قرارداد ردشده باید با ایجاد نسخه جدید قرارداد و طی مجدد مراحل تأیید انجام شود؛ تصمیم قبلی حفظ می‌شود.
- این کنترل جایگزین زنجیره ممیزی عمومی نیست و هیچ سابقه موجودی را بازنویسی نمی‌کند.

## آزمون پذیرش
1. ثبت یک تصمیم تأیید موفق باشد.
2. UPDATE مستقیم روی تصمیم ثبت‌شده در SQLite و PostgreSQL رد شود.
3. DELETE مستقیم روی تصمیم ثبت‌شده در SQLite و PostgreSQL رد شود.
4. سابقه خواندنی باقی بماند و متن/هویت تصمیم اولیه تغییر نکند.
5. CI مهاجرت 035 را اجرا و تعداد migrationها را کنترل کند.

## Idempotency for contract submission and stage decisions

The contract workflow endpoints `POST /api/contracts/{contract_id}/submit` and `POST /api/contracts/{contract_id}/approvals` accept an optional `Idempotency-Key`.

- Submission uses `contracts.submit_for_approval`; its fingerprint binds company, contract and current version. Replaying a committed submission returns the stored HTTP 200 response with `Idempotency-Replayed: true`.
- A stage decision uses `contracts.approval.record`; its fingerprint binds company, contract, current version, stage, effective approver identity, decision and normalized comment. The authenticated session remains authoritative; the client-supplied approver label is not trusted when authentication is enabled.
- Contract row locking precedes key claim. Claim occurs before lifecycle-state validation so an uncertain retry after commit replays the original result. The state update/approval ledger row, append-only audit event and replay response commit in one transaction.
- Same-key changes to contract, version, stage, effective approver, decision or comment return HTTP 409. Keys remain scoped to the authenticated actor by the shared idempotency store.
- The dashboard persists pending keys per contract/action and clears them only after a successful response; submit controls are disabled while the request is in flight.

Approval ordering, distinct-approver enforcement, the rejection/new-version rule and the archive-readiness gate are unchanged.

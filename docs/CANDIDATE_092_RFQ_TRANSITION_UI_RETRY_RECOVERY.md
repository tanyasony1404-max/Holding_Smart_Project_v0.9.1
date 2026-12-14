# Candidate 092 — recover RFQ close/cancel UI retries when browser storage is unavailable

Date: 2026-12-14

## Verified gap

The RFQ close/cancel dashboard actions already sent `Idempotency-Key`, but the client helper initialized pending state as an empty object. When `sessionStorage.getItem` failed, it did not load the in-memory fallback; an uncertain retry could therefore mint a new key. The clear path could also discard unrelated pending scopes, and a definitive HTTP 409 left a stale key behind.

This weakens retry safety when the browser disables storage or contains malformed persisted state.

## Implementation

- Merge valid persisted state with the in-memory fallback, retaining pending keys when browser storage get/set fails.
- Validate each pending key record and regenerate missing/invalid keys.
- Persist fallback state whenever storage is writable; keep the in-memory key stable when storage is unavailable.
- Clear only the exact company/RFQ/action scope; preserve unrelated scopes.
- Clear the pending key after success or definitive HTTP 409; retain it through network, timeout and 5xx uncertainty.
- Existing backend RFQ transition, authorization, audit and lifecycle rules are unchanged.

## Tests

- Node regression with unavailable browser storage, fallback reuse, company/action scope isolation, single-scope clear, invalid persisted-key repair and reload persistence.
- Dashboard action regression checks request header, in-flight submit guard/re-enable and 409 cleanup.
- Existing commercial API tests remain authoritative for close/cancel idempotency and transition rules.

## Validation results

GitHub Actions run `49271720369` completed **SUCCESS** on candidate code head `b76bbe15400cf7d9062e242ea678d4b855afa6ef`:

- Linux test suite: **231 passed, 37 skipped, 1 warning**.
- Windows SQLite suite: **231 passed, 37 skipped, 1 warning**.
- PostgreSQL 16 integration: **SUCCESS**.
- Docker application and PostgreSQL maintenance image builds: **SUCCESS**.
- Docker Compose runtime smoke: **SUCCESS**; application database role confirmed as `holding_app`.
- Windows launcher and standalone Portable EXE smoke outside source checkout: **SUCCESS**.
- Source manifest: **163/163 files verified**; extracted source archive manifest also verified 163 files.
- Windows Portable archive SHA-256: `83fa921afaae5ce37b25667dcf35ab659c8d6a33455b4962347f7af547482733`.
- CI artifact IDs: source bundle `16743260997`, source manifest `16743461613`, Windows Portable `16743510830`; expiry 2027-01-13.
- Test suites report the existing Starlette/httpx deprecation warning. PyInstaller reports the optional missing `psycopg_binary._uuid` hidden import; standalone EXE smoke passed.

## Release boundary

PR #106 remains OPEN / UNMERGED and is stacked on Candidate 091 / PR #105. It must follow its parent review/merge order. Organizational GO-LIVE remains NO-GO pending independent security review, production identity/TLS/secrets, immutable/off-site audit retention, backup/restore/DR rehearsal, 500+ concurrent user load/soak, browser E2E, UAT, monitoring and operational ownership.

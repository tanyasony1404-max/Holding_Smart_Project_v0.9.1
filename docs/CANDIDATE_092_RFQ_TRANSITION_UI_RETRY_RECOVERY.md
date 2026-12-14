# Candidate 092 — recover RFQ close/cancel UI idempotency when browser storage is unavailable

Date: 2026-12-14

## Verified gap

The RFQ close/cancel dashboard actions already sent `Idempotency-Key`, but the client helper initialized its persisted state as an empty object. When `sessionStorage.getItem` failed, the in-memory fallback was not loaded and an uncertain retry could generate a new key. The clear operation could likewise discard unrelated fallback scopes. The action handler also retained the pending key after a definitive HTTP 409.

This weakens retry safety for closing/cancelling procurement events when the browser disables storage or returns malformed stored state.

## Implementation

- Merge valid sessionStorage state with the in-memory fallback, preferring persisted entries while retaining fallback scopes when browser storage is unavailable.
- Validate each pending key record and regenerate invalid/empty keys.
- Persist fallback state whenever storage is writable; continue using the same in-memory key when get/set throws.
- Clear only the targeted RFQ/action scope; preserve other company and action scopes.
- Clear the exact pending key after definitive HTTP 409 as well as after a successful action. Keep it on network/timeout/5xx uncertainty.
- No RFQ backend transition, validation, authorization, audit, or lifecycle behavior changed.

## Tests

- Node regression with disabled browser storage, scope isolation, in-memory reuse, single-scope clear, invalid persisted key repair and reload persistence.
- Dashboard action regression checks request header, in-flight disable/re-enable and 409-only cleanup.
- Existing commercial API tests remain authoritative for server-side close/cancel idempotency and state transitions.

## Validation status

Require Linux, PostgreSQL 16 integration and Windows portable smoke on the exact candidate head.

## Release boundary

Candidate 092 is stacked on Candidate 091 / PR #105 and must follow parent review/merge order. Production GO-LIVE remains NO-GO pending security, identity, backup/DR, 500+ user load/soak, browser E2E, UAT and operations readiness.

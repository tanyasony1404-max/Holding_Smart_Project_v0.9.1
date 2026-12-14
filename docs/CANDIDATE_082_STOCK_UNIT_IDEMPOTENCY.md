# Candidate 082 — Idempotent stock-unit creation

## Scope
This candidate makes `POST /api/commercial/stock-units` safe to retry after client timeouts or transient network failures. It does not change stock-item, receipt, transfer, purchase, contract, or archive workflows.

## Behavior
- Normalize surrounding whitespace for `company_id`, `code`, and `name` before validation and persistence.
- Normalize the unit code to uppercase, preserving the existing case-insensitive business convention.
- Accept an optional `Idempotency-Key` request header. A supplied key must satisfy the shared helper's 16–128-character format.
- A repeated key by the same actor, company, and operation with the same normalized payload returns the original HTTP 201 response and `Idempotency-Replayed: true`.
- Reuse of the same key with a different payload returns HTTP 409.
- The idempotency reservation, stock-unit insert, audit event, and saved response are committed in the same database transaction.
- Requests without the header retain the existing create behavior.

## Data and security
- No new migration is added. The candidate reuses the shared idempotency implementation and the existing migration 033 table.
- Existing company manager authorization is retained. The key is scoped by company, actor, operation, and key value.
- A new stock-unit is written once and its `stock_unit.created` audit event is emitted once when requests are retried with the same key.

## Verification plan
- SQLite: normalization, first create, exact response replay, malformed key rejection, different-payload conflict, one row, and one audit event.
- PostgreSQL 16: two concurrent requests with the same key, one created row, one audit event, one replay response, and 409 on changed payload.
- The PostgreSQL integration workflow explicitly includes `tests/test_stock_unit_idempotency.py`; the ordinary Linux/Windows suites cover SQLite.

## Release status
This is a review candidate until the branch CI is complete and the patch is reviewed. Do not treat a successful code push as a production release. Organizational go-live remains subject to the security, operational, load, backup/restore, UAT, and ownership gates.

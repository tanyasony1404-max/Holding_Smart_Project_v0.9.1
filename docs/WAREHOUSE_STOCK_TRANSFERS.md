# Internal Warehouse Transfers — 0.9.1

## Scope

This phase provides internal movement of catalogue-linked stock between two active warehouses owned by the same company. It does not implement supplier dispatch, customer delivery, consumption, cost-center issue, inter-company transfer, in-transit custody, batch/serial traceability, inventory adjustment, stocktaking or valuation.

## Posting rules

- The source and destination warehouse IDs must be different, active and within the same company.
- A transfer contains at least one catalogue item; each stock item may appear once in a transfer.
- The product must be active and belong to the same company. Legacy free-text purchase-order lines cannot be transferred.
- Quantity is expressed in thousandths of the product's base unit. The item code, name and base-unit code are snapshotted on the transfer line.
- Available stock is the accepted receipt quantity, converted to base units, less accepted supplier returns, less earlier posted transfers out, plus earlier posted transfers in for the same warehouse.
- The operation posts header and lines within one transaction. An insufficient balance aborts the transaction.
- Posted transfers are immutable. Corrections must be represented by a separately authorized movement workflow; direct update/delete is rejected.
- A transfer writes a company-scoped audit event. Inventory reports expose transfer-in and transfer-out separately and calculate the net on-hand balance for each warehouse.

## Concurrency and tenant isolation

On PostgreSQL, the service locks source and destination warehouse rows in ascending ID order before checking and posting a transfer. Database triggers revalidate the active same-company warehouses, the active catalogue item and available stock, and prevent mutation of posted records. Both transfer tables have row-level security enabled and forced. The source-warehouse lock is shared with supplier-return posting so a return cannot consume the same available balance as a concurrent transfer.

Receipt quality reclassification also serializes with transfers. The API and database trigger take the receipt-line lock first and then the associated warehouse lock; while holding the warehouse lock, the trigger rejects changing accepted stock to quarantined/rejected when any quantity of that product has already been transferred out of that warehouse. This conservative guard is in place until lot/batch/serial traceability can attribute moved quantities to individual receipt lines.

SQLite initialization creates additive company-scoped tables, composite foreign keys, stock sufficiency triggers, and update/delete guards. SQLite serializes write transactions, but it is a development/runtime fallback and does not replace PostgreSQL 16 validation or concurrency/load testing for the target deployment scale.

## API

- `POST /api/commercial/stock-transfers` — specialist or higher; posts a multi-item transfer.
- `GET /api/commercial/stock-transfers?company_id=...&limit=100` — user or higher; lists the company's recent transfers.
- `GET /api/commercial/inventory?company_id=...&warehouse_id=...` — user or higher; returns the warehouse balance, including transfer-in and transfer-out buckets.

## Migration and evidence

- PostgreSQL migration: `migrations/versions/029_stock_warehouse_transfers.sql`.
- SQLite schema/trigger setup: additive initialization in `app/commercial.py`.
- Automated tests: `tests/test_commercial.py`, `tests/test_dashboard.py`, `tests/test_postgres_integration.py`.
- Verified PostgreSQL 16 evidence: GitHub Actions CI run #638 at commit `35ec2fbb85b0984d9743109a4fbe149b22034d52` completed successfully. Its `postgres-integration` job runs `tests/test_postgres_integration.py`, including an authenticated warehouse-transfer flow, cross-company access denial, insufficient-stock rejection, inventory balance checks, and database checks for forced RLS and transfer/quality guards.
- Remaining validation: dedicated parallel-transaction race tests and representative load/performance testing for the target deployment scale are still open release gates; a successful integration run is not evidence of a 500+ user load test.

## Known limitations

The current conservative quality guard blocks reclassification of the received stock product in a source warehouse after any outbound transfer of that product, even if the transfer quantity was drawn from other accepted receipts. This is deliberate until inventory lots or serials can identify exactly which receipt units moved. Returns against a receipt are similarly limited to the accepted, non-returned quantity still present in that receipt's warehouse. The system does not yet track transit state, transfer approval, cancellation, partial receipt at destination or shipping evidence.

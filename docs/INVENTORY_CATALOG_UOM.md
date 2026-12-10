# Product catalogue, unit conversion, receiving quality and transfers — main release

Status: shipped in canonical `main` commit `a2fb5b65ca4ad60658e05fbbd732546540aefddf`. Migrations `026`–`029` implement the catalogue/UOM, quality inspection, supplier-return quality guard and same-company warehouse transfers. CI run #647 on main and run #648 on an identical Git tree passed the PostgreSQL 16 integration job. PR #51 added a dedicated concurrent transfer race test. The product remains development/pre-pilot; passing CI is not production approval.

## Scope

The implementation adds company-scoped product master records with a unique SKU, name, description, category, base unit and active state. Units have company-scoped codes and one measurement dimension (`count`, `mass`, `volume`, `length`, `area`, `time` or `other`). A product may define additional units using an exact positive integer ratio:

`to_base_numerator / to_base_denominator = base units per one selected unit`.

A conversion is accepted only if selected and base units have the same dimension. The base unit is automatically registered for each product with a `1/1` ratio by the API.

## Purchase and stock behavior

A purchase-order line may remain a legacy free-text line or reference a company product plus one of that product's active UOM mappings. For linked lines, description and unit are snapshotted from the catalogue. Order, receipt and return quantities remain in the line's selected unit. The stock projection converts each receipt and return quantity independently into the base unit using fixed-point arithmetic and reports the product SKU/name/base unit. Historical line and receipt quantities are not rewritten.

## API routes

- `POST /api/commercial/stock-units` — manager creates a company unit.
- `GET /api/commercial/stock-units?company_id=...` — users list active units.
- `POST /api/commercial/stock-items` — specialist creates a company product.
- `GET /api/commercial/stock-items?company_id=...` — users list active products (use `active_only=false` to include inactive rows).
- `PATCH /api/commercial/stock-items/{stock_item_id}` — specialist updates name/description/category or active state; SKU and base unit are immutable.
- `POST /api/commercial/stock-items/{stock_item_id}/units` — specialist adds a same-dimension conversion.
- `GET /api/commercial/stock-items/{stock_item_id}/units?company_id=...` — users list the product's conversions.

`POST /api/commercial/purchase-orders/{order_id}/items` accepts optional `stock_item_id` and `stock_item_unit_id`. Supplying a catalog item without a UOM mapping defaults to the base unit; supplying a UOM mapping without a catalog item is rejected.

## Integrity controls

- SKU and unit codes are unique within a company.
- Composite keys/FKs bind product, units, UOM mappings and purchase-order lines to one company.
- PostgreSQL RLS is enabled and forced on `stock_units`, `stock_items` and `stock_item_units`; the purchase-order item policy now validates both company context and parent order.
- A PostgreSQL trigger derives/validates the purchase-order item's company from its parent order and requires active same-company item/UOM references with matching unit code.
- SQLite development uses corresponding validation triggers and application authorization.
- Existing free-text purchase-order lines remain supported for backward compatibility.

## Receiving inspection and quality disposition — shipped in main (Migration 027)

New receipt lines start in `pending` quality status and are not included in usable on-hand stock until accepted. A specialist can set a receipt line to `accepted`, `quarantined` or `rejected` using:

`PATCH /api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/items/{receipt_item_id}/quality`

The request includes `company_id`, `quality_status` and an optional `note`. A note is mandatory for quarantine or rejection. Pending items can be accepted, quarantined or rejected; quarantined items can be accepted or rejected; accepted stock can be placed on quarantine/rejected status; rejected is terminal. The API stores the inspector identity/time and writes a hash-chained audit event. SQLite and PostgreSQL constraints/triggers reject invalid status transitions and disposition changes without a reason.

The inventory projection preserves `received_quantity_milli` (all receipts) and adds accepted, pending-quality, quarantined and rejected quantity buckets. Only accepted quantities contribute to `on_hand_quantity_milli`; returns are still deducted from accepted stock. Product-linked buckets are converted to the product base unit. Existing receipt lines are backfilled/preserved as accepted so deployments do not lose previously available stock.

## Release and operational boundary

The catalogue/UOM, receipt-inspection, supplier-return quality gate and same-company warehouse-transfer capabilities documented above are shipped in main and PostgreSQL 16 CI-validated. They still require independent security review, representative load/performance testing, UAT and production deployment gates before operational go-live.

## Remaining inventory work (not included in this release)

The following are separate future capabilities and must not be confused with the shipped catalogue, receiving quality, return-quality and internal-transfer flows: serial/lot/batch and expiry traceability; issue/consumption to a location or cost center; stock adjustments; stocktaking; reservations; valuation; transfer approval/cancellation and in-transit custody; partial destination receipt. These require their own business rules, migrations, authorization model, immutable movement ledger, UI, concurrency tests and PostgreSQL 16 validation.


### Supplier-return quality gate

A supplier return cannot be posted while a receipt line is still pending inspection or quarantined. The receipt line must first have an explicit accepted or rejected disposition. This rule is enforced by the API and by database triggers so direct database writes cannot bypass the disposition gate.

## Internal warehouse transfers — shipped in main (Migration 029)

Catalog-linked stock can be transferred between two active warehouses belonging to the same company. A transfer is posted atomically and immutably: the source and destination must differ, every product line is unique, quantities are recorded in the product base unit (thousandths), and only accepted, non-returned stock can be transferred. The operation checks source availability inside the transaction, serializes movements by warehouse on PostgreSQL, writes an audit event, and updates the inventory projection as transferred-in / transferred-out quantities. Legacy free-text purchase-order items are not eligible for internal transfers because they do not have a stable catalog identity. Posted transfers cannot be edited or deleted; a correcting movement should be recorded as a separate, authorized movement type in a future phase.

API endpoints: `POST /api/commercial/stock-transfers` and `GET /api/commercial/stock-transfers?company_id=...`. The write role is `specialist`; listing requires `user` membership. Migration: `029_stock_warehouse_transfers.sql`.

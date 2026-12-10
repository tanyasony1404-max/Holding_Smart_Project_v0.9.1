# RFQ-to-Contract Traceability

## Purpose
This additive capability links a commercial RFQ to an existing contract dossier in the same company. The relation is optional so that sourcing activity that precedes contract creation remains supported.

## Data model
- `rfqs.contract_id` is nullable and company-scoped.
- PostgreSQL enforces the relationship with the composite foreign key `(company_id, contract_id) -> contracts(company_id, id)`.
- SQLite enforces the same-company invariant with insert/update triggers and a foreign key to the contract row.
- A purchase order inherits the reference through its existing `rfq_id`; no second `contract_id` is persisted on the purchase-order table.
- Receipts and returns remain attached to the purchase order and therefore retain transitive traceability.

## API and UI
- `POST /api/commercial/rfqs`: accepts optional positive integer `contract_id`.
- `GET /api/commercial/rfqs`: returns the contract reference when present.
- `POST /api/commercial/purchase-orders` and `GET /api/commercial/purchase-orders`: expose the inherited reference for the awarded order.
- The dashboard lets a user select a same-company contract when creating an RFQ and shows the relation in the RFQ and purchase-order registers.

## Control boundary
The relation does not approve the contract, establish legal effectiveness, authorize budget/spend, or bypass the existing manager award step. External CT03/Sales/Procurement source routing is not implemented by this change and remains subject to the documented owner-route decision and source-admission gates.

## Compatibility
Existing RFQs are migrated with a null `contract_id`; existing orders and all current quote/receipt/return behavior remain unchanged.

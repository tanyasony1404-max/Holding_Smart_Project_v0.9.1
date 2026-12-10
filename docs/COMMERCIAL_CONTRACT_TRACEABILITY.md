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


## Reverse dossier view

Read-only endpoint: GET /api/commercial/contracts/{contract_id}/procurement-trace?company_id=...

The endpoint runs `authorize_company` before record lookup. A caller without membership/role in the requested company is rejected with 403 before any record lookup. An authorized user requesting a contract ID absent from that company (including an ID belonging to another company) receives 404. RFQs are selected using both company_id and contract_id. Awarded purchase orders are derived by joining through the existing RFQ relation. The query does not accept a purchase-order-supplied contract ID and does not persist a duplicate key.

Receipt, return, net-received and remaining values are calculated from the order's receipt/return ledgers. Net received equals gross receipts minus returns; remaining equals order value minus net received, floored at zero. The contract register contains a Persian read-only panel for the RFQ and purchase-order lists.

This is an internal product read model for an existing, user-entered same-company link. It does not select, infer or activate the external Procurement/Sales CT03 source route, and does not authorize a purchase or change the contract lifecycle.

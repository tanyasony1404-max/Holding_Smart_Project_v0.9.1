# Candidate 125 — commercial RFQ-to-contract traceability browser verification

Date: 2026-12-22  
Parent: Candidate 124 branch head `6a109799c7b1b5a2819c6179a57f16d21835322c`  
Branch: `feature/candidate-125-commercial-contract-rfq-trace-browser-e2e-2026-12-22`

## Purpose

The RFQ-to-contract relationship and contract procurement-trace API already exist, with API-level company-scope and inheritance coverage. The dashboard also contains a contract-side read-only procurement-trace panel. The remaining gap was one authenticated real-browser journey proving that a user can create the contract dossier, bind an RFQ to it, and then see the resulting RFQ and purchase order from the contract screen.

## Browser scenario added

The existing authenticated procurement lifecycle now:
1. creates a contract dossier in the contracts form as a company specialist and verifies the HTTP 201 response;
2. loads the RFQ form's active contract selector and selects that exact company contract;
3. submits the RFQ through the rendered form and verifies the saved `contract_id` and `contract_number` in the API response;
4. continues through supplier quotation, manager comparison and purchase-order creation;
5. opens the contract register as manager, selects “پیوندهای بازرگانی” and verifies the contract-scoped trace response and rendered panel show the exact RFQ, purchase order and supplier.

The test preserves the rest of the existing procurement journey: stock catalog, warehouse, issue, receipt, quality acceptance and return.

## Scope and safeguards

- Test-only; no product API, schema, migration, business transition, or authorization behavior changes.
- The relationship remains same-company and trace-only; it does not authorize spend, approve the underlying contract, or replace procurement governance.
- The contract trace panel remains read-only.
- No new KPI, identifier, data product, endpoint or external integration is introduced.

## Verification status

- Test commit: `5145e770bbc8a8bc54acf3bbde7733f2d521fd4b`.
- Parent Candidate 124 is still completing exact-head CI on its final commit `6a109799c7b1b5a2819c6179a57f16d21835322c`; CI #1324 / run ID `51154912430` has Linux/SQLite, PostgreSQL 16 and Windows smoke successful while Chromium E2E is running.
- Candidate 125 exact-head CI: pending; it must pass the four jobs on its own final commit. This test must not be accepted solely from parent or API-only tests.
- Production / GO-LIVE remains NO-GO pending independent security assessment, SSO/MFA, externally protected immutable audit, backup/DR, monitoring/runbooks, 20+ company / 500+ user load/soak, owner decisions and UAT.

## Acceptance criteria

- The RFQ selector offers only active contracts in the selected company.
- A contract-linked RFQ is persisted through the UI and exposes the same contract ID/number in the response.
- A purchase order created from a quotation inherits the same contract relation.
- The contract's read-only procurement-trace view displays the exact RFQ, purchase order and supplier.
- The existing receiving, quality, inventory and return browser journey continues to pass.

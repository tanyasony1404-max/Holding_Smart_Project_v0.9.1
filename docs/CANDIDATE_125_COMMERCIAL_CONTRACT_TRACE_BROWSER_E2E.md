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
- Exact-head CI #1331 / run ID `51156505442` on commit `6931ba0c5bd2f7e6e75cf967b2a13d8dc3aa2c9b` completed successfully in all four jobs: Linux/SQLite, PostgreSQL 16, Chromium browser E2E and Windows smoke.
- Production / GO-LIVE remains NO-GO pending independent security assessment, SSO/MFA, externally protected immutable audit, backup/DR, monitoring/runbooks, 20+ company / 500+ user load/soak, owner decisions and UAT.

## Acceptance criteria

- The RFQ selector offers only active contracts in the selected company.
- A contract-linked RFQ is persisted through the UI and exposes the same contract ID/number in the response.
- A purchase order created from a quotation inherits the same contract relation.
- The contract's read-only procurement-trace view displays the exact RFQ, purchase order and supplier.
- The existing receiving, quality, inventory and return browser journey continues to pass.


## Exact-run artifacts and local test delivery — run #1331

- Windows Portable artifact ID: `17589616981`; nested Portable ZIP SHA-256: `18d0f007bba1e09fc5fbfa513390cdc4a38a4183ddff5ff06f7acc89dc6643dc`.
- Source Bundle artifact ID: `17588611799`; nested Source ZIP SHA-256: `b5f105322892930e6c463250f9dd1555eed9ab32e6b36338182dc2cfb14d0e5e`.
- Source Manifest artifact ID: `17589760373`; SHA-256: `b7080afed2bb103cc53ae27ef49ee07209571e7411997dfdb92e1f484dee2118`.
- Source archive: 203 entries, CRC PASS. Manifest: 190/190 files match; missing=0; mismatch=0.
- Portable archive: 1,518 entries, CRC PASS. Portable checksum list: 1,512/1,512 files match; missing=0; mismatch=0.
- Consolidated local package: `HoldingSmart_Candidate125_Local_Test_Delivery_2026-12-22.zip`, 45,150,767 bytes, SHA-256 `dc699be22b984b1acf99c6e8bcd340dad217ab6d01f8a8fe58d94dd44c98b9aa`.
- The package contains Windows Portable, source, source manifest, SHA256SUMS, Persian start guide and QA report. The portable application remains Windows single-user SQLite/loopback only; no production installation or multi-company PostgreSQL deployment is claimed.

-- Optional same-company link from a procurement RFQ to its parent contract.
-- Purchase orders inherit the reference through rfq_id; no duplicate PO contract key is stored.
ALTER TABLE rfqs
    ADD COLUMN contract_id BIGINT;

ALTER TABLE rfqs
    ADD CONSTRAINT fk_rfq_company_contract
    FOREIGN KEY(company_id,contract_id)
    REFERENCES contracts(company_id,id) ON DELETE RESTRICT;

CREATE INDEX ix_rfqs_company_contract
    ON rfqs(company_id,contract_id)
    WHERE contract_id IS NOT NULL;

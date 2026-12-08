-- Link an approved contract request to exactly one resulting draft contract.
ALTER TABLE contract_requests
    ADD COLUMN contract_id BIGINT REFERENCES contracts(id);

CREATE UNIQUE INDEX ux_contract_requests_company_contract
    ON contract_requests(company_id,contract_id)
    WHERE contract_id IS NOT NULL;

-- Add optional business identity and key commercial dates to contract cases.
-- Existing records receive safe neutral defaults; unknown values are not inferred.
ALTER TABLE contracts
    ADD COLUMN contract_type TEXT NOT NULL DEFAULT 'other'
        CHECK (contract_type IN ('service','goods_purchase','construction','nda','amendment','other')),
    ADD COLUMN counterparty_name TEXT NOT NULL DEFAULT '',
    ADD COLUMN counterparty_registration_no TEXT NOT NULL DEFAULT '',
    ADD COLUMN responsible_person TEXT NOT NULL DEFAULT '',
    ADD COLUMN amount_minor BIGINT CHECK (amount_minor IS NULL OR amount_minor >= 0),
    ADD COLUMN currency TEXT NOT NULL DEFAULT 'IRR'
        CHECK (currency ~ '^[A-Z]{3}$'),
    ADD COLUMN start_date DATE,
    ADD COLUMN end_date DATE,
    ADD COLUMN notes TEXT NOT NULL DEFAULT '',
    ADD CONSTRAINT ck_contract_date_range CHECK (
        start_date IS NULL OR end_date IS NULL OR end_date >= start_date
    );

CREATE INDEX ix_contracts_company_type_status
    ON contracts(company_id, contract_type, status, id DESC);
CREATE INDEX ix_contracts_company_end_date
    ON contracts(company_id, end_date);

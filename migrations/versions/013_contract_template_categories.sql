-- Categorize contract templates without changing existing template content.
ALTER TABLE contract_templates
    ADD COLUMN category TEXT NOT NULL DEFAULT 'عمومی';

CREATE INDEX ix_contract_templates_company_category_active
    ON contract_templates(company_id, category, active, name);

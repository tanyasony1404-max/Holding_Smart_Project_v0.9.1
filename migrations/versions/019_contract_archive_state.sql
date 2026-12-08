-- Keep contract lifecycle and archive state independent.
ALTER TABLE contracts
    ADD COLUMN archive_status TEXT NOT NULL DEFAULT 'active'
        CHECK(archive_status IN ('active','archived')),
    ADD COLUMN archived_at TIMESTAMPTZ,
    ADD COLUMN archived_by TEXT;

-- Preserve historical archives; only normalize lifecycle where the stored approval proves it.
UPDATE contracts
SET archive_status='archived',
    status=CASE WHEN approved_version=current_version THEN 'approved' ELSE status END
WHERE status='archived';

CREATE INDEX ix_contracts_company_archive_status
    ON contracts(company_id,archive_status,status,id DESC);

CREATE OR REPLACE FUNCTION guard_contract_document_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    parent_company TEXT;
    parent_status TEXT;
    parent_archive_status TEXT;
    current_version_number INTEGER;
BEGIN
    SELECT c.company_id,c.status,c.archive_status,c.current_version
      INTO parent_company,parent_status,parent_archive_status,current_version_number
    FROM public.contracts c
    WHERE c.id=NEW.contract_id;

    IF NOT FOUND OR parent_company IS DISTINCT FROM NEW.company_id THEN
        RAISE EXCEPTION 'document contract/company association is invalid'
            USING ERRCODE = 'foreign_key_violation';
    END IF;
    IF parent_archive_status = 'archived' OR parent_status = 'archived' THEN
        RAISE EXCEPTION 'cannot add documents to an archived contract'
            USING ERRCODE = 'check_violation';
    END IF;
    IF current_version_number IS DISTINCT FROM NEW.version_number THEN
        RAISE EXCEPTION 'documents must be attached to the current contract version'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

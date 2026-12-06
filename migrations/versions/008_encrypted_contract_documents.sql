-- Encrypted contract attachment metadata, pinned to a specific immutable contract version.
CREATE TABLE contract_documents (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    contract_id BIGINT NOT NULL,
    version_number INTEGER NOT NULL CHECK(version_number > 0),
    object_key TEXT NOT NULL UNIQUE,
    original_filename TEXT NOT NULL,
    media_type TEXT NOT NULL CHECK(media_type IN (
        'application/pdf',
        'image/png',
        'image/jpeg',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )),
    size_bytes BIGINT NOT NULL CHECK(size_bytes > 0 AND size_bytes <= 10485760),
    sha256 TEXT NOT NULL CHECK(length(sha256) = 64),
    uploaded_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_contract_document_version
        FOREIGN KEY(contract_id,version_number)
        REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT
);
CREATE INDEX ix_contract_documents_company_contract
    ON contract_documents(company_id,contract_id,version_number,created_at DESC);
CREATE INDEX ix_contract_documents_contract_created
    ON contract_documents(contract_id,created_at DESC,id DESC);

CREATE OR REPLACE FUNCTION guard_contract_document_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    parent_company TEXT;
    parent_status TEXT;
    current_version_number INTEGER;
BEGIN
    SELECT c.company_id,c.status,c.current_version
      INTO parent_company,parent_status,current_version_number
    FROM public.contracts c
    WHERE c.id=NEW.contract_id;

    IF NOT FOUND OR parent_company IS DISTINCT FROM NEW.company_id THEN
        RAISE EXCEPTION 'document contract/company association is invalid'
            USING ERRCODE = 'foreign_key_violation';
    END IF;
    IF parent_status = 'archived' THEN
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

CREATE TRIGGER trg_contract_documents_insert_guard
BEFORE INSERT ON contract_documents
FOR EACH ROW EXECUTE FUNCTION guard_contract_document_insert();

CREATE OR REPLACE FUNCTION prevent_contract_document_metadata_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'contract document metadata is immutable'
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$;

CREATE TRIGGER trg_contract_documents_no_update
BEFORE UPDATE ON contract_documents
FOR EACH ROW EXECUTE FUNCTION prevent_contract_document_metadata_mutation();

CREATE TRIGGER trg_contract_documents_no_delete
BEFORE DELETE ON contract_documents
FOR EACH ROW EXECUTE FUNCTION prevent_contract_document_metadata_mutation();

ALTER TABLE contract_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE contract_documents FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_contract_documents ON contract_documents
USING (company_id = holding_private.current_company_id())
WITH CHECK (company_id = holding_private.current_company_id());

REVOKE UPDATE, DELETE ON contract_documents FROM PUBLIC;

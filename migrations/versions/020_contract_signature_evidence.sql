-- Immutable, tenant-scoped evidence that a signed-copy artifact was recorded
-- against the exact currently approved contract version.
CREATE TABLE contract_signatures (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    contract_id BIGINT NOT NULL,
    version_number INTEGER NOT NULL CHECK(version_number > 0),
    signer_name TEXT NOT NULL CHECK(length(btrim(signer_name)) > 0),
    signer_capacity TEXT NOT NULL CHECK(length(btrim(signer_capacity)) > 0),
    authority_reference TEXT NOT NULL CHECK(length(btrim(authority_reference)) > 0),
    signing_method TEXT NOT NULL CHECK(signing_method IN ('manual','electronic')),
    signed_at TIMESTAMPTZ NOT NULL,
    evidence_document_id TEXT NOT NULL,
    evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256)=64 AND evidence_sha256 !~ '[^0-9a-f]'),
    verification_status TEXT NOT NULL DEFAULT 'recorded_unverified'
        CHECK(verification_status='recorded_unverified'),
    recorded_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_contract_signature_company
        FOREIGN KEY(company_id,contract_id)
        REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_signature_version
        FOREIGN KEY(contract_id,version_number)
        REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_signature_document
        FOREIGN KEY(evidence_document_id)
        REFERENCES contract_documents(id) ON DELETE RESTRICT,
    CONSTRAINT uq_contract_signature_evidence
        UNIQUE(company_id,contract_id,version_number,evidence_document_id,signer_name,authority_reference)
);

CREATE INDEX ix_contract_signatures_company_contract
    ON contract_signatures(company_id,contract_id,version_number,signed_at,id);

ALTER TABLE contract_signatures ENABLE ROW LEVEL SECURITY;
ALTER TABLE contract_signatures FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_contract_signatures ON contract_signatures
USING (company_id=holding_private.current_company_id())
WITH CHECK (company_id=holding_private.current_company_id());

CREATE OR REPLACE FUNCTION guard_contract_signature_evidence_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    parent_status TEXT;
    parent_archive_status TEXT;
    parent_company TEXT;
    current_version_number INTEGER;
    approved_version_number INTEGER;
    document_company TEXT;
    document_contract_id BIGINT;
    document_version_number INTEGER;
    document_sha256 TEXT;
    document_media_type TEXT;
BEGIN
    SELECT c.company_id,c.status,c.archive_status,c.current_version,c.approved_version
      INTO parent_company,parent_status,parent_archive_status,
           current_version_number,approved_version_number
    FROM public.contracts c
    WHERE c.id=NEW.contract_id
    FOR UPDATE;

    IF NOT FOUND OR parent_company IS DISTINCT FROM NEW.company_id THEN
        RAISE EXCEPTION 'signature contract/company association is invalid'
            USING ERRCODE='foreign_key_violation';
    END IF;
    IF parent_status <> 'approved'
       OR approved_version_number IS DISTINCT FROM current_version_number
       OR NEW.version_number IS DISTINCT FROM current_version_number
       OR parent_archive_status <> 'active' THEN
        RAISE EXCEPTION 'signature evidence requires the current approved active contract version'
            USING ERRCODE='check_violation';
    END IF;

    SELECT d.company_id,d.contract_id,d.version_number,d.sha256,d.media_type
      INTO document_company,document_contract_id,document_version_number,
           document_sha256,document_media_type
    FROM public.contract_documents d
    WHERE d.id=NEW.evidence_document_id;

    IF NOT FOUND
       OR document_company IS DISTINCT FROM NEW.company_id
       OR document_contract_id IS DISTINCT FROM NEW.contract_id
       OR document_version_number IS DISTINCT FROM NEW.version_number
       OR document_sha256 IS DISTINCT FROM NEW.evidence_sha256
       OR document_media_type NOT IN ('application/pdf','image/png','image/jpeg') THEN
        RAISE EXCEPTION 'signature evidence document does not match the contract version'
            USING ERRCODE='foreign_key_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_contract_signatures_insert_guard
BEFORE INSERT ON contract_signatures
FOR EACH ROW EXECUTE FUNCTION guard_contract_signature_evidence_insert();

CREATE OR REPLACE FUNCTION prevent_contract_signature_evidence_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'contract signature evidence is immutable'
        USING ERRCODE='integrity_constraint_violation';
END;
$$;

CREATE TRIGGER trg_contract_signatures_no_update
BEFORE UPDATE ON contract_signatures
FOR EACH ROW EXECUTE FUNCTION prevent_contract_signature_evidence_mutation();

CREATE TRIGGER trg_contract_signatures_no_delete
BEFORE DELETE ON contract_signatures
FOR EACH ROW EXECUTE FUNCTION prevent_contract_signature_evidence_mutation();

REVOKE UPDATE, DELETE ON contract_signatures FROM PUBLIC;
REVOKE UPDATE, DELETE ON contract_signatures FROM holding_app;
),
    verification_status TEXT NOT NULL DEFAULT 'recorded_unverified'
        CHECK(verification_status='recorded_unverified'),
    recorded_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_contract_signature_company
        FOREIGN KEY(company_id,contract_id)
        REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_signature_version
        FOREIGN KEY(contract_id,version_number)
        REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_signature_document
        FOREIGN KEY(evidence_document_id)
        REFERENCES contract_documents(id) ON DELETE RESTRICT
);

CREATE INDEX ix_contract_signatures_company_contract
    ON contract_signatures(company_id,contract_id,version_number,signed_at,id);

ALTER TABLE contract_signatures ENABLE ROW LEVEL SECURITY;
ALTER TABLE contract_signatures FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_contract_signatures ON contract_signatures
USING (company_id=holding_private.current_company_id())
WITH CHECK (company_id=holding_private.current_company_id());

CREATE OR REPLACE FUNCTION guard_contract_signature_evidence_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    parent_status TEXT;
    parent_archive_status TEXT;
    parent_company TEXT;
    current_version_number INTEGER;
    approved_version_number INTEGER;
    document_company TEXT;
    document_contract_id BIGINT;
    document_version_number INTEGER;
    document_sha256 TEXT;
    document_media_type TEXT;
BEGIN
    SELECT c.company_id,c.status,c.archive_status,c.current_version,c.approved_version
      INTO parent_company,parent_status,parent_archive_status,
           current_version_number,approved_version_number
    FROM public.contracts c
    WHERE c.id=NEW.contract_id
    FOR UPDATE;

    IF NOT FOUND OR parent_company IS DISTINCT FROM NEW.company_id THEN
        RAISE EXCEPTION 'signature contract/company association is invalid'
            USING ERRCODE='foreign_key_violation';
    END IF;
    IF parent_status <> 'approved'
       OR approved_version_number IS DISTINCT FROM current_version_number
       OR NEW.version_number IS DISTINCT FROM current_version_number
       OR parent_archive_status <> 'active' THEN
        RAISE EXCEPTION 'signature evidence requires the current approved active contract version'
            USING ERRCODE='check_violation';
    END IF;

    SELECT d.company_id,d.contract_id,d.version_number,d.sha256,d.media_type
      INTO document_company,document_contract_id,document_version_number,
           document_sha256,document_media_type
    FROM public.contract_documents d
    WHERE d.id=NEW.evidence_document_id;

    IF NOT FOUND
       OR document_company IS DISTINCT FROM NEW.company_id
       OR document_contract_id IS DISTINCT FROM NEW.contract_id
       OR document_version_number IS DISTINCT FROM NEW.version_number
       OR document_sha256 IS DISTINCT FROM NEW.evidence_sha256
       OR document_media_type NOT IN ('application/pdf','image/png','image/jpeg') THEN
        RAISE EXCEPTION 'signature evidence document does not match the contract version'
            USING ERRCODE='foreign_key_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_contract_signatures_insert_guard
BEFORE INSERT ON contract_signatures
FOR EACH ROW EXECUTE FUNCTION guard_contract_signature_evidence_insert();

CREATE OR REPLACE FUNCTION prevent_contract_signature_evidence_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'contract signature evidence is immutable'
        USING ERRCODE='integrity_constraint_violation';
END;
$$;

CREATE TRIGGER trg_contract_signatures_no_update
BEFORE UPDATE ON contract_signatures
FOR EACH ROW EXECUTE FUNCTION prevent_contract_signature_evidence_mutation();

CREATE TRIGGER trg_contract_signatures_no_delete
BEFORE DELETE ON contract_signatures
FOR EACH ROW EXECUTE FUNCTION prevent_contract_signature_evidence_mutation();

REVOKE UPDATE, DELETE ON contract_signatures FROM PUBLIC;
REVOKE UPDATE, DELETE ON contract_signatures FROM holding_app;

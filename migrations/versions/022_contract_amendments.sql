-- CT-02: immutable parent-child lineage for contract amendments.
-- The parent contract and its approved base version are never edited by this feature.

CREATE TABLE contract_amendments (
    amendment_contract_id BIGINT PRIMARY KEY,
    company_id TEXT NOT NULL,
    parent_contract_id BIGINT NOT NULL,
    parent_version_number INTEGER NOT NULL CHECK(parent_version_number > 0),
    amendment_number INTEGER NOT NULL CHECK(amendment_number > 0),
    amendment_type TEXT NOT NULL
        CHECK(amendment_type IN ('supplemental','modifying','replacement','termination','other')),
    reason TEXT NOT NULL CHECK(length(btrim(reason)) BETWEEN 1 AND 2000),
    change_summary TEXT NOT NULL CHECK(length(btrim(change_summary)) BETWEEN 1 AND 2000),
    before_text TEXT NOT NULL CHECK(length(btrim(before_text)) BETWEEN 1 AND 50000),
    after_text TEXT NOT NULL CHECK(length(btrim(after_text)) BETWEEN 1 AND 50000),
    parent_version_sha256 CHAR(64) NOT NULL
        CHECK(parent_version_sha256 ~ '^[0-9a-f]{64}$'),
    created_by TEXT NOT NULL CHECK(length(btrim(created_by)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_contract_amendment_company_child
        FOREIGN KEY(company_id,amendment_contract_id)
        REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_amendment_company_parent
        FOREIGN KEY(company_id,parent_contract_id)
        REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_amendment_parent_version
        FOREIGN KEY(parent_contract_id,parent_version_number)
        REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT,
    CONSTRAINT ck_contract_amendment_not_self
        CHECK(amendment_contract_id <> parent_contract_id),
    CONSTRAINT uq_contract_amendment_parent_number
        UNIQUE(company_id,parent_contract_id,amendment_number)
);

CREATE INDEX ix_contract_amendments_company_parent
    ON contract_amendments(company_id,parent_contract_id,amendment_number DESC);
CREATE INDEX ix_contract_amendments_company_child
    ON contract_amendments(company_id,amendment_contract_id);

ALTER TABLE contract_amendments ENABLE ROW LEVEL SECURITY;
ALTER TABLE contract_amendments FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_contract_amendments
    ON contract_amendments
    USING(company_id=holding_private.current_company_id())
    WITH CHECK(company_id=holding_private.current_company_id());

CREATE OR REPLACE FUNCTION public.guard_contract_amendment_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public, holding_private
AS $contract_amendment_guard$
DECLARE
    parent_company TEXT;
    parent_status TEXT;
    parent_archive_status TEXT;
    parent_current_version INTEGER;
    parent_approved_version INTEGER;
    child_company TEXT;
    child_type TEXT;
    child_status TEXT;
    child_archive_status TEXT;
    child_current_version INTEGER;
    parent_body TEXT;
    child_body TEXT;
BEGIN
    SELECT company_id,status,archive_status,current_version,approved_version
      INTO parent_company,parent_status,parent_archive_status,
           parent_current_version,parent_approved_version
    FROM public.contracts
    WHERE id=NEW.parent_contract_id
    FOR UPDATE;

    IF NOT FOUND OR parent_company IS DISTINCT FROM NEW.company_id THEN
        RAISE EXCEPTION 'amendment parent does not belong to the same company'
            USING ERRCODE='foreign_key_violation';
    END IF;

    IF parent_status IS DISTINCT FROM 'approved'
       OR parent_approved_version IS DISTINCT FROM parent_current_version
       OR NEW.parent_version_number IS DISTINCT FROM parent_current_version THEN
        RAISE EXCEPTION 'amendment must reference the exact currently approved parent version'
            USING ERRCODE='check_violation';
    END IF;

    SELECT body_snapshot INTO parent_body
    FROM public.contract_versions
    WHERE contract_id=NEW.parent_contract_id
      AND version_number=NEW.parent_version_number;

    IF NOT FOUND OR parent_body IS DISTINCT FROM NEW.before_text THEN
        RAISE EXCEPTION 'amendment before text must match the exact approved parent version snapshot'
            USING ERRCODE='check_violation';
    END IF;

    SELECT company_id,contract_type,status,archive_status,current_version
      INTO child_company,child_type,child_status,child_archive_status,child_current_version
    FROM public.contracts
    WHERE id=NEW.amendment_contract_id;

    IF NOT FOUND OR child_company IS DISTINCT FROM NEW.company_id
       OR child_type IS DISTINCT FROM 'amendment'
       OR child_status IS DISTINCT FROM 'draft'
       OR child_archive_status IS DISTINCT FROM 'active'
       OR child_current_version IS DISTINCT FROM 1 THEN
        RAISE EXCEPTION 'amendment child must be a new active draft contract in the same company'
            USING ERRCODE='check_violation';
    END IF;

    SELECT body_snapshot INTO child_body
    FROM public.contract_versions
    WHERE contract_id=NEW.amendment_contract_id AND version_number=1;

    IF NOT FOUND OR child_body IS DISTINCT FROM NEW.after_text THEN
        RAISE EXCEPTION 'amendment final text must match the child contract first-version snapshot'
            USING ERRCODE='check_violation';
    END IF;

    RETURN NEW;
END;
$contract_amendment_guard$;

CREATE TRIGGER trg_contract_amendments_insert_guard
BEFORE INSERT ON contract_amendments
FOR EACH ROW EXECUTE FUNCTION public.guard_contract_amendment_insert();

CREATE OR REPLACE FUNCTION public.prevent_contract_amendment_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $contract_amendment_immutable$
BEGIN
    RAISE EXCEPTION 'contract amendment lineage is immutable; create a new related amendment'
        USING ERRCODE='integrity_constraint_violation';
END;
$contract_amendment_immutable$;

CREATE TRIGGER trg_contract_amendments_no_update
BEFORE UPDATE ON contract_amendments
FOR EACH ROW EXECUTE FUNCTION public.prevent_contract_amendment_mutation();

CREATE TRIGGER trg_contract_amendments_no_delete
BEFORE DELETE ON contract_amendments
FOR EACH ROW EXECUTE FUNCTION public.prevent_contract_amendment_mutation();

-- Contract version snapshots are the immutable base for amendments and approvals.
CREATE OR REPLACE FUNCTION public.prevent_contract_version_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $contract_version_immutable$
BEGIN
    RAISE EXCEPTION 'contract version snapshots are immutable; create a new version'
        USING ERRCODE='integrity_constraint_violation';
END;
$contract_version_immutable$;

DROP TRIGGER IF EXISTS trg_contract_versions_no_update ON contract_versions;
DROP TRIGGER IF EXISTS trg_contract_versions_no_delete ON contract_versions;
CREATE TRIGGER trg_contract_versions_no_update
BEFORE UPDATE ON contract_versions
FOR EACH ROW EXECUTE FUNCTION public.prevent_contract_version_mutation();
CREATE TRIGGER trg_contract_versions_no_delete
BEFORE DELETE ON contract_versions
FOR EACH ROW EXECUTE FUNCTION public.prevent_contract_version_mutation();

REVOKE UPDATE, DELETE ON contract_amendments FROM PUBLIC;
REVOKE UPDATE, DELETE ON contract_amendments FROM holding_app;
REVOKE UPDATE, DELETE ON contract_versions FROM PUBLIC;
REVOKE UPDATE, DELETE ON contract_versions FROM holding_app;

-- Append-only independent review records for version-bound contract signature evidence.
CREATE TABLE contract_signature_reviews (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    contract_id BIGINT NOT NULL,
    signature_id TEXT NOT NULL REFERENCES contract_signatures(id) ON DELETE RESTRICT,
    version_number INTEGER NOT NULL CHECK(version_number > 0),
    decision TEXT NOT NULL CHECK(decision IN ('accepted','rejected')),
    review_note TEXT NOT NULL CHECK(length(btrim(review_note)) > 0),
    reviewed_by TEXT NOT NULL CHECK(length(btrim(reviewed_by)) > 0),
    reviewed_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_contract_signature_review_company
        FOREIGN KEY(company_id,contract_id)
        REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_signature_review_version
        FOREIGN KEY(contract_id,version_number)
        REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT,
    CONSTRAINT uq_contract_signature_review_actor
        UNIQUE(signature_id,reviewed_by)
);

CREATE INDEX ix_contract_signature_reviews_latest
    ON contract_signature_reviews(signature_id,reviewed_at DESC,id DESC);

ALTER TABLE contract_signature_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE contract_signature_reviews FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_contract_signature_reviews ON contract_signature_reviews
USING (company_id=holding_private.current_company_id())
WITH CHECK (company_id=holding_private.current_company_id());

CREATE OR REPLACE FUNCTION guard_contract_signature_review_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    parent_company TEXT;
    parent_status TEXT;
    parent_archive_status TEXT;
    current_version_number INTEGER;
    approved_version_number INTEGER;
    signature_company TEXT;
    signature_contract_id BIGINT;
    signature_version_number INTEGER;
    signature_recorder TEXT;
BEGIN
    SELECT c.company_id,c.status,c.archive_status,c.current_version,c.approved_version,
           s.company_id,s.contract_id,s.version_number,s.recorded_by
      INTO parent_company,parent_status,parent_archive_status,
           current_version_number,approved_version_number,
           signature_company,signature_contract_id,signature_version_number,signature_recorder
    FROM public.contracts c
    JOIN public.contract_signatures s ON s.contract_id=c.id AND s.company_id=c.company_id
    WHERE c.id=NEW.contract_id AND s.id=NEW.signature_id
    FOR UPDATE OF c;

    IF NOT FOUND
       OR parent_company IS DISTINCT FROM NEW.company_id
       OR signature_company IS DISTINCT FROM NEW.company_id
       OR signature_contract_id IS DISTINCT FROM NEW.contract_id
       OR signature_version_number IS DISTINCT FROM NEW.version_number
       OR parent_status <> 'approved'
       OR approved_version_number IS DISTINCT FROM current_version_number
       OR NEW.version_number IS DISTINCT FROM current_version_number
       OR parent_archive_status <> 'active'
       OR lower(signature_recorder) = lower(NEW.reviewed_by) THEN
        RAISE EXCEPTION 'signature review requires a different reviewer and the exact approved active version'
            USING ERRCODE='check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_contract_signature_reviews_insert_guard
BEFORE INSERT ON contract_signature_reviews
FOR EACH ROW EXECUTE FUNCTION guard_contract_signature_review_insert();

CREATE OR REPLACE FUNCTION prevent_contract_signature_review_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'contract signature reviews are immutable'
        USING ERRCODE='integrity_constraint_violation';
END;
$$;

CREATE TRIGGER trg_contract_signature_reviews_no_update
BEFORE UPDATE ON contract_signature_reviews
FOR EACH ROW EXECUTE FUNCTION prevent_contract_signature_review_mutation();

CREATE TRIGGER trg_contract_signature_reviews_no_delete
BEFORE DELETE ON contract_signature_reviews
FOR EACH ROW EXECUTE FUNCTION prevent_contract_signature_review_mutation();

CREATE OR REPLACE FUNCTION guard_contract_archive_signature_review()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public, holding_private
AS $archive_review_guard$
BEGIN
    -- Lifecycle status is no longer the archive command. Reject legacy clients
    -- that try to archive by changing status, including direct SQL and dual-field
    -- updates. Existing historical rows are left untouched by this transition guard.
    IF NEW.status='archived' AND OLD.status IS DISTINCT FROM 'archived' THEN
        RAISE EXCEPTION 'legacy status-based archive is disabled; use archive_status'
            USING ERRCODE='check_violation';
    END IF;

    IF NEW.archive_status='archived' AND OLD.archive_status IS DISTINCT FROM 'archived' THEN
        IF NOT EXISTS (
            SELECT 1 FROM public.contract_signatures s
            WHERE s.company_id=NEW.company_id
              AND s.contract_id=NEW.id
              AND s.version_number=NEW.current_version
        ) THEN
            RAISE EXCEPTION 'contract archive requires signature evidence for the current version'
                USING ERRCODE='check_violation';
        END IF;

        IF EXISTS (
            SELECT 1 FROM public.contract_signatures s
            WHERE s.company_id=NEW.company_id
              AND s.contract_id=NEW.id
              AND s.version_number=NEW.current_version
              AND NOT EXISTS (
                  SELECT 1 FROM public.contract_signature_reviews r
                  WHERE r.signature_id=s.id
                    AND r.id=(
                        SELECT r2.id FROM public.contract_signature_reviews r2
                        WHERE r2.signature_id=s.id
                        ORDER BY r2.reviewed_at DESC,r2.id DESC LIMIT 1
                    )
                    AND r.decision='accepted'
              )
        ) THEN
            RAISE EXCEPTION 'contract archive requires the latest independent review of every signature evidence item to be accepted'
                USING ERRCODE='check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$archive_review_guard$;

CREATE TRIGGER trg_contracts_archive_signature_gate
BEFORE UPDATE OF archive_status,status ON contracts
FOR EACH ROW EXECUTE FUNCTION guard_contract_archive_signature_review();

CREATE OR REPLACE FUNCTION reject_new_contract_with_legacy_archive_status()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public, holding_private
AS $legacy_archive_guard$
BEGIN
    IF NEW.status='archived' THEN
        RAISE EXCEPTION 'new contracts cannot use the legacy archived lifecycle status; use archive_status after approval'
            USING ERRCODE='check_violation';
    END IF;
    RETURN NEW;
END;
$legacy_archive_guard$;

CREATE TRIGGER trg_contracts_reject_legacy_archive_insert
BEFORE INSERT ON contracts
FOR EACH ROW EXECUTE FUNCTION reject_new_contract_with_legacy_archive_status();

REVOKE UPDATE, DELETE ON contract_signature_reviews FROM PUBLIC;
REVOKE UPDATE, DELETE ON contract_signature_reviews FROM holding_app;

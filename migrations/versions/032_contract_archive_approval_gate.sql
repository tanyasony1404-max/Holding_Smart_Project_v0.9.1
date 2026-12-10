-- Require a currently approved contract version in the same archive-state update.
-- Signature evidence may have been registered earlier; that evidence alone must not
-- authorize archiving after the contract lifecycle or approved version has changed.
CREATE OR REPLACE FUNCTION guard_contract_archive_signature_review()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public, holding_private
AS $archive_review_guard$
BEGIN
    IF NEW.status='archived' AND OLD.status IS DISTINCT FROM 'archived' THEN
        RAISE EXCEPTION 'legacy status-based archive is disabled; use archive_status'
            USING ERRCODE='check_violation';
    END IF;

    IF NEW.archive_status='archived' AND OLD.archive_status IS DISTINCT FROM 'archived' THEN
        IF NEW.status IS DISTINCT FROM 'approved'
           OR NEW.approved_version IS NULL
           OR NEW.approved_version IS DISTINCT FROM NEW.current_version THEN
            RAISE EXCEPTION 'contract archive requires the currently approved contract version'
                USING ERRCODE='check_violation';
        END IF;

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

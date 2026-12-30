-- Bind independent contract-signature reviews to the signed current PostgreSQL actor.
-- The preceding migration only compared reviewed_by with the signature recorder;
-- this guard prevents a caller from supplying another person's reviewer identity.
CREATE OR REPLACE FUNCTION public.guard_contract_signature_review_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog, public, holding_private
AS $signature_review_identity_guard$
DECLARE
    v_user_id BIGINT;
    v_company_id TEXT;
    v_actor_email TEXT;
    v_role_allowed BOOLEAN := FALSE;
    v_parent_company TEXT;
    v_parent_status TEXT;
    v_parent_archive_status TEXT;
    v_current_version_number INTEGER;
    v_approved_version_number INTEGER;
    v_signature_company TEXT;
    v_signature_contract_id BIGINT;
    v_signature_version_number INTEGER;
    v_signature_recorder TEXT;
BEGIN
    v_user_id := holding_private.current_authenticated_user_id();
    v_company_id := holding_private.current_company_id();
    v_actor_email := lower(btrim(holding_private.current_authenticated_user_email()));

    IF v_user_id IS NULL OR v_company_id IS NULL OR v_actor_email IS NULL
       OR v_actor_email = '' THEN
        RAISE EXCEPTION 'signature review requires a valid signed user and company context'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    IF NEW.company_id IS DISTINCT FROM v_company_id
       OR lower(btrim(COALESCE(NEW.reviewed_by, ''))) IS DISTINCT FROM v_actor_email THEN
        RAISE EXCEPTION 'signature review reviewed_by must match the authenticated user and company'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    -- Keep this SECURITY INVOKER so company_memberships RLS exposes only the
    -- authenticated user's own membership rows to this trigger.
    SELECT EXISTS (
        SELECT 1
          FROM public.company_memberships m
         WHERE m.user_id = v_user_id
           AND m.company_id = v_company_id
           AND m.role IN ('manager', 'senior_manager')
    )
      INTO v_role_allowed;
    IF NOT v_role_allowed THEN
        RAISE EXCEPTION 'authenticated user role is not permitted to review contract signatures'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    -- Store the canonical active-account email even when the caller supplied
    -- a case/whitespace variant of their own address.
    NEW.reviewed_by := v_actor_email;

    SELECT c.company_id, c.status, c.archive_status, c.current_version,
           c.approved_version, s.company_id, s.contract_id,
           s.version_number, s.recorded_by
      INTO v_parent_company, v_parent_status, v_parent_archive_status,
           v_current_version_number, v_approved_version_number,
           v_signature_company, v_signature_contract_id,
           v_signature_version_number, v_signature_recorder
      FROM public.contracts c
      JOIN public.contract_signatures s
        ON s.contract_id = c.id AND s.company_id = c.company_id
     WHERE c.id = NEW.contract_id
       AND s.id = NEW.signature_id
     FOR UPDATE OF c;

    IF NOT FOUND
       OR v_parent_company IS DISTINCT FROM NEW.company_id
       OR v_signature_company IS DISTINCT FROM NEW.company_id
       OR v_signature_contract_id IS DISTINCT FROM NEW.contract_id
       OR v_signature_version_number IS DISTINCT FROM NEW.version_number
       OR v_parent_status IS DISTINCT FROM 'approved'
       OR v_approved_version_number IS DISTINCT FROM v_current_version_number
       OR NEW.version_number IS DISTINCT FROM v_current_version_number
       OR v_parent_archive_status IS DISTINCT FROM 'active'
       OR lower(btrim(COALESCE(v_signature_recorder, ''))) = v_actor_email THEN
        RAISE EXCEPTION 'signature review requires a different reviewer and the exact approved active version'
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$signature_review_identity_guard$;

ALTER FUNCTION public.guard_contract_signature_review_insert() OWNER TO holding_migrator;
REVOKE ALL ON FUNCTION public.guard_contract_signature_review_insert() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.guard_contract_signature_review_insert() TO holding_app;

-- The trigger itself remains the sole call path; preserve the historical trigger name.
DROP TRIGGER IF EXISTS trg_contract_signature_reviews_insert_guard
    ON public.contract_signature_reviews;
CREATE TRIGGER trg_contract_signature_reviews_insert_guard
BEFORE INSERT ON public.contract_signature_reviews
FOR EACH ROW EXECUTE FUNCTION public.guard_contract_signature_review_insert();

-- Bind every PostgreSQL approval-ledger insert to the authenticated tenant member.
-- The API already enforces these rules; this trigger makes the database boundary
-- independently reject forged approver identities, out-of-order stages and role escalation.
CREATE OR REPLACE FUNCTION holding_private.validate_contract_approval_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $approval_insert_guard$
DECLARE
    v_user_id BIGINT;
    v_company_id TEXT;
    v_actor_email TEXT;
    v_contract_company TEXT;
    v_contract_status TEXT;
    v_current_version INTEGER;
    v_version_creator TEXT;
    v_role_allowed BOOLEAN := FALSE;
BEGIN
    v_user_id := holding_private.current_authenticated_user_id();
    v_company_id := holding_private.current_company_id();
    IF v_user_id IS NULL OR v_company_id IS NULL THEN
        RAISE EXCEPTION 'contract approval insert requires a valid signed user and company context'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    SELECT lower(btrim(u.email))
      INTO v_actor_email
      FROM public.auth_users u
     WHERE u.id = v_user_id
       AND u.is_active = 1;
    IF v_actor_email IS NULL
       OR lower(btrim(COALESCE(NEW.approver_id, ''))) IS DISTINCT FROM v_actor_email THEN
        RAISE EXCEPTION 'contract approval approver_id must match the authenticated user'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    IF NEW.stage NOT IN ('legal', 'finance', 'executive')
       OR NEW.decision NOT IN ('approved', 'rejected') THEN
        RAISE EXCEPTION 'contract approval stage or decision is invalid'
            USING ERRCODE = 'check_violation';
    END IF;

    SELECT c.company_id, c.status, c.current_version
      INTO v_contract_company, v_contract_status, v_current_version
      FROM public.contracts c
     WHERE c.id = NEW.contract_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'contract approval references an unknown contract'
            USING ERRCODE = 'foreign_key_violation';
    END IF;
    IF v_contract_company IS DISTINCT FROM v_company_id THEN
        RAISE EXCEPTION 'contract approval is outside the authenticated company'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF v_contract_status IS DISTINCT FROM 'review'
       OR v_current_version IS DISTINCT FROM NEW.version_number THEN
        RAISE EXCEPTION 'contract approval must target the current version in review'
            USING ERRCODE = 'check_violation';
    END IF;

    SELECT lower(btrim(v.created_by))
      INTO v_version_creator
      FROM public.contract_versions v
     WHERE v.contract_id = NEW.contract_id
       AND v.version_number = NEW.version_number;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'contract approval references an unknown contract version'
            USING ERRCODE = 'foreign_key_violation';
    END IF;
    IF v_version_creator = v_actor_email THEN
        RAISE EXCEPTION 'the contract version creator cannot approve that version'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM public.contract_approvals a
         WHERE a.contract_id = NEW.contract_id
           AND a.version_number = NEW.version_number
           AND lower(btrim(a.approver_id)) = v_actor_email
    ) THEN
        RAISE EXCEPTION 'one authenticated user cannot approve multiple stages of the same version'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    IF NEW.stage = 'legal' THEN
        IF EXISTS (
            SELECT 1 FROM public.contract_approvals a
             WHERE a.contract_id = NEW.contract_id
               AND a.version_number = NEW.version_number
        ) THEN
            RAISE EXCEPTION 'legal must be the first approval stage'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.stage = 'finance' THEN
        IF NOT EXISTS (
            SELECT 1 FROM public.contract_approvals a
             WHERE a.contract_id = NEW.contract_id
               AND a.version_number = NEW.version_number
               AND a.stage = 'legal'
               AND a.decision = 'approved'
        ) THEN
            RAISE EXCEPTION 'finance approval requires prior legal approval for the same version'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.stage = 'executive' THEN
        IF NOT EXISTS (
            SELECT 1 FROM public.contract_approvals a
             WHERE a.contract_id = NEW.contract_id
               AND a.version_number = NEW.version_number
               AND a.stage = 'legal'
               AND a.decision = 'approved'
        ) OR NOT EXISTS (
            SELECT 1 FROM public.contract_approvals a
             WHERE a.contract_id = NEW.contract_id
               AND a.version_number = NEW.version_number
               AND a.stage = 'finance'
               AND a.decision = 'approved'
        ) THEN
            RAISE EXCEPTION 'executive approval requires prior legal and finance approval for the same version'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    IF NEW.stage = 'executive' THEN
        SELECT EXISTS (
            SELECT 1 FROM public.company_memberships m
             WHERE m.user_id = v_user_id
               AND m.company_id = v_company_id
               AND m.role = 'senior_manager'
        ) INTO v_role_allowed;
    ELSE
        SELECT EXISTS (
            SELECT 1 FROM public.company_memberships m
             WHERE m.user_id = v_user_id
               AND m.company_id = v_company_id
               AND m.role IN ('manager', 'senior_manager')
        ) INTO v_role_allowed;
    END IF;
    IF NOT v_role_allowed THEN
        RAISE EXCEPTION 'authenticated user role is not permitted for this contract approval stage'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    RETURN NEW;
END;
$approval_insert_guard$;

-- The non-login identity lookup role owns the SECURITY DEFINER trigger and bypasses
-- tenant RLS only inside this narrowly scoped validation function.
GRANT SELECT ON public.contracts, public.contract_versions, public.contract_approvals
    TO holding_auth_lookup;
ALTER FUNCTION holding_private.validate_contract_approval_insert() OWNER TO holding_auth_lookup;
REVOKE ALL ON FUNCTION holding_private.validate_contract_approval_insert() FROM PUBLIC;

CREATE TRIGGER trg_contract_approvals_validate_insert_identity
BEFORE INSERT ON public.contract_approvals
FOR EACH ROW EXECUTE FUNCTION holding_private.validate_contract_approval_insert();

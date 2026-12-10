-- Company-scoped account assignment for contractual obligations.
ALTER TABLE contract_obligations
    ADD COLUMN assigned_user_id BIGINT
    REFERENCES auth_users(id) ON DELETE RESTRICT;

CREATE INDEX ix_contract_obligations_assignee
    ON contract_obligations(company_id,assigned_user_id,status,due_date,id);

-- A narrow SECURITY DEFINER function lets the application list active account
-- names for assignment without granting it direct access to other users' identity rows.
CREATE OR REPLACE FUNCTION holding_private.list_contract_obligation_assignees(
    p_company_id TEXT
)
RETURNS TABLE(user_id BIGINT, full_name TEXT)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    v_actor_id BIGINT;
    v_context_company TEXT;
BEGIN
    v_actor_id := holding_private.current_authenticated_user_id();
    v_context_company := holding_private.current_company_id();

    IF v_actor_id IS NULL OR v_context_company IS DISTINCT FROM p_company_id THEN
        RAISE EXCEPTION 'specialist company context required'
            USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.company_memberships m
        WHERE m.user_id = v_actor_id
          AND m.company_id = p_company_id
          AND m.role IN ('specialist','manager','senior_manager')
    ) THEN
        RAISE EXCEPTION 'specialist company context required'
            USING ERRCODE = '42501';
    END IF;

    RETURN QUERY
    SELECT u.id,u.full_name
    FROM public.company_memberships m
    JOIN public.auth_users u ON u.id=m.user_id
    WHERE m.company_id=p_company_id AND u.is_active=1
    GROUP BY u.id,u.full_name
    ORDER BY lower(u.full_name),u.id;
END;
$$;

ALTER FUNCTION holding_private.list_contract_obligation_assignees(TEXT)
    OWNER TO holding_auth_lookup;
GRANT EXECUTE ON FUNCTION holding_private.current_company_id() TO holding_auth_lookup;
REVOKE ALL ON FUNCTION holding_private.list_contract_obligation_assignees(TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION holding_private.list_contract_obligation_assignees(TEXT) TO holding_app;

-- Serialize assignment checks with company membership/offboarding mutations.
-- The same advisory lock namespace is used by migration 025.
CREATE OR REPLACE FUNCTION holding_private.validate_contract_obligation_assignee()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
BEGIN
    IF NEW.assigned_user_id IS NULL THEN
        RETURN NEW;
    END IF;

    PERFORM pg_advisory_xact_lock(
        hashtextextended(
            'holding-smart:user-membership:' || NEW.assigned_user_id::TEXT,
            0
        )
    );

    IF NOT EXISTS (
        SELECT 1
        FROM public.company_memberships m
        JOIN public.auth_users u ON u.id=m.user_id
        WHERE m.user_id=NEW.assigned_user_id
          AND m.company_id=NEW.company_id
          AND u.is_active=1
    ) THEN
        RAISE EXCEPTION 'contract obligation assignee must be an active member of the same company'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$;

ALTER FUNCTION holding_private.validate_contract_obligation_assignee()
    OWNER TO holding_auth_lookup;
REVOKE ALL ON FUNCTION holding_private.validate_contract_obligation_assignee() FROM PUBLIC;

DROP TRIGGER IF EXISTS trg_validate_contract_obligation_assignee
    ON public.contract_obligations;
CREATE TRIGGER trg_validate_contract_obligation_assignee
BEFORE INSERT OR UPDATE OF company_id,assigned_user_id ON public.contract_obligations
FOR EACH ROW EXECUTE FUNCTION holding_private.validate_contract_obligation_assignee();

-- Prevent an assigned user from becoming an orphaned owner when a membership
-- is removed or an account is deactivated. The same lock namespace as 025
-- serializes these changes against assignment/reassignment.
GRANT SELECT ON public.contract_obligations TO holding_auth_lookup;

CREATE OR REPLACE FUNCTION holding_private.prevent_contract_obligation_assignee_offboarding()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    v_user_id BIGINT;
    v_company_id TEXT;
BEGIN
    IF TG_TABLE_NAME = 'auth_users' THEN
        IF OLD.is_active = 1 AND NEW.is_active = 0 THEN
            PERFORM pg_advisory_xact_lock(
                hashtextextended('holding-smart:user-membership:' || OLD.id::TEXT, 0)
            );
            IF EXISTS (
                SELECT 1 FROM public.contract_obligations o
                WHERE o.assigned_user_id=OLD.id
                  AND o.status IN ('open','in_progress')
            ) THEN
                RAISE EXCEPTION 'reassign open contract obligations before deactivating the account'
                    USING ERRCODE = '23514';
            END IF;
        END IF;
        RETURN NEW;
    END IF;

    IF TG_OP = 'UPDATE'
       AND OLD.user_id IS NOT DISTINCT FROM NEW.user_id
       AND OLD.company_id IS NOT DISTINCT FROM NEW.company_id THEN
        RETURN NEW;
    END IF;

    v_user_id := OLD.user_id;
    v_company_id := OLD.company_id;
    PERFORM pg_advisory_xact_lock(
        hashtextextended('holding-smart:user-membership:' || v_user_id::TEXT, 0)
    );

    IF EXISTS (
        SELECT 1 FROM public.contract_obligations o
        WHERE o.company_id=v_company_id AND o.assigned_user_id=v_user_id
          AND o.status IN ('open','in_progress')
    ) AND NOT EXISTS (
        SELECT 1 FROM public.company_memberships m
        WHERE m.company_id=v_company_id AND m.user_id=v_user_id
          AND m.role<>OLD.role
    ) THEN
        RAISE EXCEPTION 'reassign open contract obligations before removing the last company membership'
            USING ERRCODE = '23514';
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

ALTER FUNCTION holding_private.prevent_contract_obligation_assignee_offboarding()
    OWNER TO holding_auth_lookup;
REVOKE ALL ON FUNCTION holding_private.prevent_contract_obligation_assignee_offboarding() FROM PUBLIC;

DROP TRIGGER IF EXISTS trg_guard_contract_obligation_membership_delete
    ON public.company_memberships;
CREATE TRIGGER trg_guard_contract_obligation_membership_delete
BEFORE DELETE ON public.company_memberships
FOR EACH ROW EXECUTE FUNCTION holding_private.prevent_contract_obligation_assignee_offboarding();

DROP TRIGGER IF EXISTS trg_guard_contract_obligation_membership_update
    ON public.company_memberships;
CREATE TRIGGER trg_guard_contract_obligation_membership_update
BEFORE UPDATE OF user_id,company_id ON public.company_memberships
FOR EACH ROW EXECUTE FUNCTION holding_private.prevent_contract_obligation_assignee_offboarding();

DROP TRIGGER IF EXISTS trg_guard_contract_obligation_user_deactivation
    ON public.auth_users;
CREATE TRIGGER trg_guard_contract_obligation_user_deactivation
BEFORE UPDATE OF is_active ON public.auth_users
FOR EACH ROW EXECUTE FUNCTION holding_private.prevent_contract_obligation_assignee_offboarding();

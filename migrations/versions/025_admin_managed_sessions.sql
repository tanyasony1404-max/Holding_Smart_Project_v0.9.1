-- Senior-manager session administration without granting the API role direct access
-- to auth_users or auth_sessions. These functions only enumerate/revoke sessions
-- for members of the signed active company context.
CREATE OR REPLACE FUNCTION holding_private.list_company_member_sessions(
    p_company_id TEXT
)
RETURNS TABLE (
    user_id BIGINT,
    email TEXT,
    full_name TEXT,
    is_active SMALLINT,
    roles TEXT[],
    active_session_count BIGINT,
    is_multi_company BOOLEAN
)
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
        RAISE EXCEPTION 'senior-manager company context required'
            USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.company_memberships m
        WHERE m.user_id = v_actor_id
          AND m.company_id = p_company_id
          AND m.role = 'senior_manager'
    ) THEN
        RAISE EXCEPTION 'senior-manager company context required'
            USING ERRCODE = '42501';
    END IF;

    RETURN QUERY
    SELECT
        u.id,
        u.email,
        u.full_name,
        u.is_active,
        array_agg(DISTINCT member.role ORDER BY member.role)::TEXT[],
        CASE
            WHEN COUNT(DISTINCT all_memberships.company_id) > 1 THEN NULL
            ELSE COUNT(DISTINCT s.token_hash)::BIGINT
        END,
        COUNT(DISTINCT all_memberships.company_id) > 1
    FROM public.company_memberships member
    JOIN public.auth_users u ON u.id = member.user_id
    LEFT JOIN public.company_memberships all_memberships
        ON all_memberships.user_id = u.id
    LEFT JOIN public.auth_sessions s
        ON s.user_id = u.id
       AND s.revoked_at IS NULL
       AND s.expires_at > extract(epoch FROM statement_timestamp())::BIGINT
    WHERE member.company_id = p_company_id
    GROUP BY u.id, u.email, u.full_name, u.is_active
    ORDER BY lower(u.full_name), u.id;
END;
$$;

CREATE OR REPLACE FUNCTION holding_private.revoke_company_member_sessions(
    p_company_id TEXT,
    p_target_user_id BIGINT,
    p_revoked_at BIGINT
)
RETURNS BIGINT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    v_actor_id BIGINT;
    v_context_company TEXT;
    v_company_count BIGINT;
    v_revoked_count BIGINT;
BEGIN
    v_actor_id := holding_private.current_authenticated_user_id();
    v_context_company := holding_private.current_company_id();

    IF v_actor_id IS NULL OR v_context_company IS DISTINCT FROM p_company_id THEN
        RAISE EXCEPTION 'senior-manager company context required'
            USING ERRCODE = '42501';
    END IF;

    IF p_target_user_id IS NULL OR p_target_user_id <= 0
       OR p_revoked_at IS NULL OR p_revoked_at <= 0 THEN
        RAISE EXCEPTION 'invalid target user or revocation timestamp'
            USING ERRCODE = '22023';
    END IF;

    IF p_target_user_id = v_actor_id THEN
        RAISE EXCEPTION 'self-revocation must use the account-owned logout endpoint'
            USING ERRCODE = '22023';
    END IF;

    -- Serialize against every membership mutation for both the actor and target.
    -- Locks are acquired in stable ID order to avoid reciprocal-revocation deadlocks.
    PERFORM pg_advisory_xact_lock(
        hashtextextended(
            'holding-smart:user-membership:' || LEAST(v_actor_id, p_target_user_id)::TEXT,
            0
        )
    );
    IF v_actor_id <> p_target_user_id THEN
        PERFORM pg_advisory_xact_lock(
            hashtextextended(
                'holding-smart:user-membership:' || GREATEST(v_actor_id, p_target_user_id)::TEXT,
                0
            )
        );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.company_memberships m
        WHERE m.user_id = v_actor_id
          AND m.company_id = p_company_id
          AND m.role = 'senior_manager'
    ) THEN
        RAISE EXCEPTION 'senior-manager company context required'
            USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.company_memberships m
        WHERE m.user_id = p_target_user_id AND m.company_id = p_company_id
    ) THEN
        RAISE EXCEPTION 'target is not a member of this company'
            USING ERRCODE = 'P0002';
    END IF;

    SELECT COUNT(DISTINCT m.company_id)
      INTO v_company_count
      FROM public.company_memberships m
     WHERE m.user_id = p_target_user_id;

    IF v_company_count <> 1 THEN
        RAISE EXCEPTION 'multi-company account cannot be revoked from one company'
            USING ERRCODE = '22023';
    END IF;

    UPDATE public.auth_sessions
       SET revoked_at = p_revoked_at
     WHERE user_id = p_target_user_id
       AND revoked_at IS NULL
       AND expires_at > p_revoked_at;

    GET DIAGNOSTICS v_revoked_count = ROW_COUNT;
    RETURN v_revoked_count;
END;
$$;

ALTER FUNCTION holding_private.list_company_member_sessions(TEXT)
    OWNER TO holding_auth_lookup;
ALTER FUNCTION holding_private.revoke_company_member_sessions(TEXT, BIGINT, BIGINT)
    OWNER TO holding_auth_lookup;

REVOKE ALL ON FUNCTION holding_private.list_company_member_sessions(TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION holding_private.revoke_company_member_sessions(TEXT, BIGINT, BIGINT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION holding_private.list_company_member_sessions(TEXT) TO holding_app;
GRANT EXECUTE ON FUNCTION holding_private.revoke_company_member_sessions(TEXT, BIGINT, BIGINT) TO holding_app;

-- Every membership mutation shares the same transaction-scoped advisory lock.
-- This also covers provisioning paths that do not call the application helper.
CREATE OR REPLACE FUNCTION holding_private.serialize_company_membership_change()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    v_user_id BIGINT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_user_id := OLD.user_id;
        PERFORM pg_advisory_xact_lock(
            hashtextextended(
                'holding-smart:user-membership:' || v_user_id::TEXT,
                0
            )
        );
        RETURN OLD;
    END IF;

    IF TG_OP = 'UPDATE' AND OLD.user_id <> NEW.user_id THEN
        PERFORM pg_advisory_xact_lock(
            hashtextextended(
                'holding-smart:user-membership:' || LEAST(OLD.user_id, NEW.user_id)::TEXT,
                0
            )
        );
        PERFORM pg_advisory_xact_lock(
            hashtextextended(
                'holding-smart:user-membership:' || GREATEST(OLD.user_id, NEW.user_id)::TEXT,
                0
            )
        );
        RETURN NEW;
    END IF;

    v_user_id := NEW.user_id;
    PERFORM pg_advisory_xact_lock(
        hashtextextended(
            'holding-smart:user-membership:' || v_user_id::TEXT,
            0
        )
    );
    RETURN NEW;
END;
$$;

ALTER FUNCTION holding_private.serialize_company_membership_change()
    OWNER TO holding_auth_lookup;

REVOKE ALL ON FUNCTION holding_private.serialize_company_membership_change() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION holding_private.serialize_company_membership_change() TO holding_provisioner;

DROP TRIGGER IF EXISTS trg_company_memberships_serialize_user_scope
    ON public.company_memberships;
CREATE TRIGGER trg_company_memberships_serialize_user_scope
BEFORE INSERT OR UPDATE OR DELETE ON public.company_memberships
FOR EACH ROW EXECUTE FUNCTION holding_private.serialize_company_membership_change();

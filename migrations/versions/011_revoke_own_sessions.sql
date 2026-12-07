-- Allow an authenticated account to revoke all of its own sessions.
-- The SECURITY DEFINER boundary is bound to the short-lived signed user context;
-- the API role cannot UPDATE auth_sessions directly.
CREATE OR REPLACE FUNCTION holding_private.revoke_user_sessions(
    p_user_id BIGINT,
    p_revoked_at BIGINT
)
RETURNS BIGINT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    v_authenticated_user_id BIGINT;
    v_revoked_count BIGINT;
BEGIN
    v_authenticated_user_id := holding_private.current_authenticated_user_id();

    IF v_authenticated_user_id IS NULL
       OR v_authenticated_user_id <> p_user_id THEN
        RAISE EXCEPTION 'cannot revoke sessions for another user'
            USING ERRCODE = '42501';
    END IF;

    UPDATE public.auth_sessions
       SET revoked_at = p_revoked_at
     WHERE user_id = p_user_id
       AND revoked_at IS NULL;

    GET DIAGNOSTICS v_revoked_count = ROW_COUNT;
    RETURN v_revoked_count;
END;
$$;

ALTER FUNCTION holding_private.revoke_user_sessions(BIGINT, BIGINT)
    OWNER TO holding_auth_lookup;

REVOKE ALL ON FUNCTION holding_private.revoke_user_sessions(BIGINT, BIGINT)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION holding_private.revoke_user_sessions(BIGINT, BIGINT)
    TO holding_app;

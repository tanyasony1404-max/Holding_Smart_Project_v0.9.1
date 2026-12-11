-- Self-service password changes with account-before-session lock ordering.
-- The API role can execute narrow SECURITY DEFINER functions but cannot read or
-- directly update password hashes or session rows.

GRANT UPDATE (password_hash) ON public.auth_users TO holding_auth_lookup;

CREATE OR REPLACE FUNCTION holding_private.lock_user_for_session_issue(
    p_user_id BIGINT,
    p_expected_password_hash TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    v_authenticated_user_id BIGINT;
BEGIN
    v_authenticated_user_id := holding_private.current_authenticated_user_id();

    IF v_authenticated_user_id IS NULL OR v_authenticated_user_id <> p_user_id THEN
        RETURN FALSE;
    END IF;

    -- Login takes the account lock before creating a session. Password changes
    -- take the same account lock before locking or revoking any sessions.
    PERFORM 1
    FROM public.auth_users u
    WHERE u.id = p_user_id
      AND u.is_active = 1
      AND u.password_hash = p_expected_password_hash
    FOR UPDATE;

    RETURN FOUND;
END;
$$;

ALTER FUNCTION holding_private.lock_user_for_session_issue(BIGINT, TEXT)
    OWNER TO holding_auth_lookup;

REVOKE ALL ON FUNCTION holding_private.lock_user_for_session_issue(BIGINT, TEXT)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION holding_private.lock_user_for_session_issue(BIGINT, TEXT)
    TO holding_app;

CREATE OR REPLACE FUNCTION holding_private.change_own_password_and_revoke_sessions(
    p_user_id BIGINT,
    p_token_hash TEXT,
    p_expected_password_hash TEXT,
    p_new_password_hash TEXT,
    p_changed_at BIGINT,
    p_now BIGINT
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

    IF v_authenticated_user_id IS NULL OR v_authenticated_user_id <> p_user_id THEN
        RETURN -2;
    END IF;

    IF p_new_password_hash IS NULL
       OR p_new_password_hash NOT LIKE 'pbkdf2_sha256$%'
       OR length(p_new_password_hash) > 256 THEN
        RAISE EXCEPTION 'invalid password hash format'
            USING ERRCODE = '22023';
    END IF;

    -- Every operation that changes both account and session state locks in this
    -- order: auth_users first, auth_sessions second.
    PERFORM 1
    FROM public.auth_users u
    WHERE u.id = p_user_id
      AND u.is_active = 1
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN -2;
    END IF;

    PERFORM 1
    FROM public.auth_sessions s
    WHERE s.token_hash = p_token_hash
      AND s.user_id = p_user_id
      AND s.revoked_at IS NULL
      AND s.expires_at > p_now
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN -2;
    END IF;

    UPDATE public.auth_users
       SET password_hash = p_new_password_hash
     WHERE id = p_user_id
       AND is_active = 1
       AND password_hash = p_expected_password_hash;

    IF NOT FOUND THEN
        RETURN -1;
    END IF;

    UPDATE public.auth_sessions
       SET revoked_at = p_changed_at
     WHERE user_id = p_user_id
       AND revoked_at IS NULL;

    GET DIAGNOSTICS v_revoked_count = ROW_COUNT;
    RETURN v_revoked_count;
END;
$$;

ALTER FUNCTION holding_private.change_own_password_and_revoke_sessions(
    BIGINT, TEXT, TEXT, TEXT, BIGINT, BIGINT
) OWNER TO holding_auth_lookup;

REVOKE ALL ON FUNCTION holding_private.change_own_password_and_revoke_sessions(
    BIGINT, TEXT, TEXT, TEXT, BIGINT, BIGINT
) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION holding_private.change_own_password_and_revoke_sessions(
    BIGINT, TEXT, TEXT, TEXT, BIGINT, BIGINT
) TO holding_app;

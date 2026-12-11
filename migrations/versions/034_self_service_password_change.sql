-- Self-service password changes. Account and session locks use one global order:
-- account row first, then session rows. Login and logout-all follow that order too.
-- The NOLOGIN BYPASSRLS role owns these narrowly scoped SECURITY DEFINER functions.
GRANT UPDATE (password_hash) ON public.auth_users TO holding_auth_lookup;
GRANT UPDATE (revoked_at) ON public.auth_sessions TO holding_auth_lookup;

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

-- Replace the previous implementation so logout-all serializes with login and
-- password changes. Keep the existing function signature.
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
    IF v_authenticated_user_id IS NULL OR v_authenticated_user_id <> p_user_id THEN
        RAISE EXCEPTION 'cannot revoke sessions for another user'
            USING ERRCODE = '42501';
    END IF;

    PERFORM 1
      FROM public.auth_users u
     WHERE u.id = p_user_id AND u.is_active = 1
     FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 0;
    END IF;

    UPDATE public.auth_sessions
       SET revoked_at = p_revoked_at
     WHERE user_id = p_user_id AND revoked_at IS NULL;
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

    IF p_token_hash IS NULL OR p_token_hash !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'invalid session token digest' USING ERRCODE = '22023';
    END IF;
    IF p_new_password_hash IS NULL
       OR p_new_password_hash NOT LIKE 'pbkdf2_sha256$%'
       OR length(p_new_password_hash) > 256 THEN
        RAISE EXCEPTION 'invalid password hash format' USING ERRCODE = '22023';
    END IF;

    -- Global lock order: the account row is locked before session rows.
    PERFORM 1
      FROM public.auth_users u
     WHERE u.id = p_user_id AND u.is_active = 1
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
     WHERE user_id = p_user_id AND revoked_at IS NULL;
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

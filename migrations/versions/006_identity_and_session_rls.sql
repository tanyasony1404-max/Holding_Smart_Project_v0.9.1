-- Restrict identity and session records to the authenticated user.
-- User lookups and token validation are performed through narrow SECURITY DEFINER functions.
CREATE OR REPLACE FUNCTION holding_private.current_authenticated_user_id()
RETURNS BIGINT
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    v_user_id TEXT;
    v_issued_at TEXT;
    v_signature TEXT;
    v_secret BYTEA;
    v_expected TEXT;
BEGIN
    v_user_id := NULLIF(current_setting('holding.user_id', true), '');
    v_issued_at := NULLIF(current_setting('holding.user_issued_at', true), '');
    v_signature := NULLIF(current_setting('holding.user_signature', true), '');

    IF v_user_id IS NULL OR v_issued_at IS NULL OR v_signature IS NULL
       OR v_user_id !~ '^[0-9]+$' OR v_issued_at !~ '^[0-9]+$' THEN
        RETURN NULL;
    END IF;

    IF abs(extract(epoch FROM statement_timestamp())::BIGINT - v_issued_at::BIGINT) > 900 THEN
        RETURN NULL;
    END IF;

    SELECT secret INTO v_secret
    FROM holding_private.rls_secrets
    WHERE id = 1;

    IF v_secret IS NULL THEN
        RETURN NULL;
    END IF;

    v_expected := encode(
        public.hmac(
            convert_to('user:' || v_user_id || ':' || v_issued_at, 'UTF8'),
            v_secret,
            'sha256'
        ),
        'hex'
    );

    IF v_signature IS DISTINCT FROM v_expected THEN
        RETURN NULL;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.auth_users u
        WHERE u.id = v_user_id::BIGINT AND u.is_active = 1
    ) THEN
        RETURN NULL;
    END IF;

    RETURN v_user_id::BIGINT;
EXCEPTION
    WHEN OTHERS THEN
        RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION holding_private.lookup_active_user_by_email(p_email TEXT)
RETURNS TABLE(id BIGINT, email TEXT, full_name TEXT, password_hash TEXT)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
    SELECT u.id, u.email, u.full_name, u.password_hash
    FROM public.auth_users u
    WHERE lower(u.email) = lower(trim(p_email))
      AND u.is_active = 1
    LIMIT 1
$$;

CREATE OR REPLACE FUNCTION holding_private.resolve_active_session(
    p_token_hash TEXT,
    p_now BIGINT
)
RETURNS TABLE(user_id BIGINT, email TEXT, full_name TEXT, token_hash TEXT)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
    SELECT u.id, u.email, u.full_name, s.token_hash
    FROM public.auth_sessions s
    JOIN public.auth_users u ON u.id = s.user_id
    WHERE s.token_hash = p_token_hash
      AND s.revoked_at IS NULL
      AND s.expires_at > p_now
      AND u.is_active = 1
    LIMIT 1
$$;

CREATE OR REPLACE FUNCTION holding_private.revoke_current_session(
    p_token_hash TEXT,
    p_revoked_at BIGINT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
BEGIN
    UPDATE public.auth_sessions
    SET revoked_at = p_revoked_at
    WHERE token_hash = p_token_hash
      AND revoked_at IS NULL;
    RETURN FOUND;
END;
$$;

-- The lookup owner must be able to own and execute definer functions in the private schema.
GRANT USAGE, CREATE ON SCHEMA holding_private TO holding_auth_lookup;
GRANT USAGE ON SCHEMA public TO holding_auth_lookup;

-- The no-login lookup role is the only owner of the definer functions.
ALTER FUNCTION holding_private.current_company_id() OWNER TO holding_auth_lookup;
ALTER FUNCTION holding_private.current_authenticated_user_id() OWNER TO holding_auth_lookup;
ALTER FUNCTION holding_private.lookup_active_user_by_email(TEXT) OWNER TO holding_auth_lookup;
ALTER FUNCTION holding_private.resolve_active_session(TEXT, BIGINT) OWNER TO holding_auth_lookup;
ALTER FUNCTION holding_private.revoke_current_session(TEXT, BIGINT) OWNER TO holding_auth_lookup;

REVOKE ALL ON FUNCTION holding_private.current_authenticated_user_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION holding_private.lookup_active_user_by_email(TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION holding_private.resolve_active_session(TEXT, BIGINT) FROM PUBLIC;
REVOKE ALL ON FUNCTION holding_private.revoke_current_session(TEXT, BIGINT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION holding_private.current_authenticated_user_id() TO holding_app;
GRANT EXECUTE ON FUNCTION holding_private.lookup_active_user_by_email(TEXT) TO holding_app;
GRANT EXECUTE ON FUNCTION holding_private.resolve_active_session(TEXT, BIGINT) TO holding_app;
GRANT EXECUTE ON FUNCTION holding_private.revoke_current_session(TEXT, BIGINT) TO holding_app;

ALTER TABLE auth_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE auth_users FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS identity_user_scope ON auth_users;
CREATE POLICY identity_user_scope ON auth_users
USING (id = holding_private.current_authenticated_user_id())
WITH CHECK (id = holding_private.current_authenticated_user_id());

ALTER TABLE company_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE company_memberships FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS identity_membership_scope ON company_memberships;
CREATE POLICY identity_membership_scope ON company_memberships
USING (user_id = holding_private.current_authenticated_user_id())
WITH CHECK (user_id = holding_private.current_authenticated_user_id());

ALTER TABLE auth_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE auth_sessions FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS identity_session_scope ON auth_sessions;
CREATE POLICY identity_session_scope ON auth_sessions
USING (user_id = holding_private.current_authenticated_user_id())
WITH CHECK (user_id = holding_private.current_authenticated_user_id());

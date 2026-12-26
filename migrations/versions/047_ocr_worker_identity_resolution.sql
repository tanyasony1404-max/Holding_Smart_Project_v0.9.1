-- Resolve the active worker identity through the same signed session context
-- used by identity RLS. The runtime role receives function execution only;
-- it does not receive direct SELECT on auth_users.
CREATE OR REPLACE FUNCTION holding_private.current_authenticated_user_email()
RETURNS TEXT
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
    SELECT u.email
    FROM public.auth_users u
    WHERE u.id = holding_private.current_authenticated_user_id()
      AND u.is_active = 1
    LIMIT 1
$$;

ALTER FUNCTION holding_private.current_authenticated_user_email() OWNER TO holding_auth_lookup;
REVOKE ALL ON FUNCTION holding_private.current_authenticated_user_email() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION holding_private.current_authenticated_user_email() TO holding_app;

-- Minimize the no-login SECURITY DEFINER owner's view of obligation data.
-- Migration 023 originally granted table-wide SELECT for assignment/offboarding
-- guards. Those functions only inspect company, assignee and lifecycle status.
REVOKE ALL ON TABLE public.contract_obligations FROM holding_auth_lookup;

GRANT SELECT (company_id, assigned_user_id, status)
    ON TABLE public.contract_obligations
    TO holding_auth_lookup;

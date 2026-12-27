-- Contract approval decisions are governance evidence and must remain append-only.
-- The runtime API role may read and insert approvals, but cannot rewrite history.
CREATE OR REPLACE FUNCTION prevent_contract_approval_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'contract approval history is immutable'
        USING ERRCODE = '55000';
END;
$$;

CREATE TRIGGER trg_contract_approvals_prevent_update
BEFORE UPDATE ON public.contract_approvals
FOR EACH ROW EXECUTE FUNCTION prevent_contract_approval_mutation();

CREATE TRIGGER trg_contract_approvals_prevent_delete
BEFORE DELETE ON public.contract_approvals
FOR EACH ROW EXECUTE FUNCTION prevent_contract_approval_mutation();

REVOKE UPDATE, DELETE ON public.contract_approvals FROM holding_app;

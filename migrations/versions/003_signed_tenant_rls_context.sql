-- Signed, transaction-local tenant context. The app role can set custom GUCs,
-- but cannot forge the HMAC without HOLDING_RLS_SECRET (kept in a private schema).
CREATE SCHEMA IF NOT EXISTS holding_private;
REVOKE ALL ON SCHEMA holding_private FROM PUBLIC;

CREATE TABLE IF NOT EXISTS holding_private.rls_secrets (
    id SMALLINT PRIMARY KEY CHECK (id = 1),
    secret BYTEA NOT NULL
);
REVOKE ALL ON TABLE holding_private.rls_secrets FROM PUBLIC;

CREATE OR REPLACE FUNCTION holding_private.current_company_id()
RETURNS TEXT
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, holding_private
AS $$
DECLARE
    v_company TEXT;
    v_user_id TEXT;
    v_issued_at TEXT;
    v_signature TEXT;
    v_secret BYTEA;
    v_expected TEXT;
BEGIN
    v_company := NULLIF(current_setting('holding.company_id', true), '');
    v_user_id := NULLIF(current_setting('holding.user_id', true), '');
    v_issued_at := NULLIF(current_setting('holding.issued_at', true), '');
    v_signature := NULLIF(current_setting('holding.signature', true), '');

    IF v_company IS NULL OR v_user_id IS NULL OR v_issued_at IS NULL
       OR v_signature IS NULL OR v_user_id !~ '^[0-9]+$'
       OR v_issued_at !~ '^[0-9]+$' THEN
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
            convert_to(v_company || ':' || v_user_id || ':' || v_issued_at, 'UTF8'),
            v_secret,
            'sha256'
        ),
        'hex'
    );

    IF v_signature IS DISTINCT FROM v_expected THEN
        RETURN NULL;
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.company_memberships m
        WHERE m.user_id::TEXT = v_user_id
          AND m.company_id = v_company
    ) THEN
        RETURN NULL;
    END IF;

    RETURN v_company;
EXCEPTION
    WHEN OTHERS THEN
        RETURN NULL;
END;
$$;

REVOKE ALL ON FUNCTION holding_private.current_company_id() FROM PUBLIC;
GRANT USAGE ON SCHEMA holding_private TO holding_app;
GRANT EXECUTE ON FUNCTION holding_private.current_company_id() TO holding_app;

DROP POLICY IF EXISTS tenant_scope_contracts ON contracts;
CREATE POLICY tenant_scope_contracts ON contracts
USING (company_id = holding_private.current_company_id())
WITH CHECK (company_id = holding_private.current_company_id());

DROP POLICY IF EXISTS tenant_scope_contract_templates ON contract_templates;
CREATE POLICY tenant_scope_contract_templates ON contract_templates
USING (company_id = holding_private.current_company_id())
WITH CHECK (company_id = holding_private.current_company_id());

DROP POLICY IF EXISTS tenant_scope_contract_versions ON contract_versions;
CREATE POLICY tenant_scope_contract_versions ON contract_versions
USING (
    EXISTS (
        SELECT 1 FROM public.contracts c
        WHERE c.id = contract_versions.contract_id
          AND c.company_id = holding_private.current_company_id()
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM public.contracts c
        WHERE c.id = contract_versions.contract_id
          AND c.company_id = holding_private.current_company_id()
    )
);

DROP POLICY IF EXISTS tenant_scope_contract_approvals ON contract_approvals;
CREATE POLICY tenant_scope_contract_approvals ON contract_approvals
USING (
    EXISTS (
        SELECT 1 FROM public.contracts c
        WHERE c.id = contract_approvals.contract_id
          AND c.company_id = holding_private.current_company_id()
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM public.contracts c
        WHERE c.id = contract_approvals.contract_id
          AND c.company_id = holding_private.current_company_id()
    )
);

DROP POLICY IF EXISTS tenant_scope_suppliers ON suppliers;
CREATE POLICY tenant_scope_suppliers ON suppliers
USING (company_id = holding_private.current_company_id())
WITH CHECK (company_id = holding_private.current_company_id());

DROP POLICY IF EXISTS tenant_scope_rfqs ON rfqs;
CREATE POLICY tenant_scope_rfqs ON rfqs
USING (company_id = holding_private.current_company_id())
WITH CHECK (company_id = holding_private.current_company_id());

DROP POLICY IF EXISTS tenant_scope_rfq_invitations ON rfq_invitations;
CREATE POLICY tenant_scope_rfq_invitations ON rfq_invitations
USING (
    EXISTS (
        SELECT 1 FROM public.rfqs r
        WHERE r.id = rfq_invitations.rfq_id
          AND r.company_id = holding_private.current_company_id()
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM public.rfqs r
        WHERE r.id = rfq_invitations.rfq_id
          AND r.company_id = holding_private.current_company_id()
    )
);

DROP POLICY IF EXISTS tenant_scope_quotations ON quotations;
CREATE POLICY tenant_scope_quotations ON quotations
USING (
    EXISTS (
        SELECT 1 FROM public.rfqs r
        WHERE r.id = quotations.rfq_id
          AND r.company_id = holding_private.current_company_id()
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM public.rfqs r
        WHERE r.id = quotations.rfq_id
          AND r.company_id = holding_private.current_company_id()
    )
);

DROP POLICY IF EXISTS tenant_scope_purchase_orders ON purchase_orders;
CREATE POLICY tenant_scope_purchase_orders ON purchase_orders
USING (company_id = holding_private.current_company_id())
WITH CHECK (company_id = holding_private.current_company_id());

DROP POLICY IF EXISTS tenant_scope_purchase_order_receipts ON purchase_order_receipts;
CREATE POLICY tenant_scope_purchase_order_receipts ON purchase_order_receipts
USING (
    EXISTS (
        SELECT 1 FROM public.purchase_orders p
        WHERE p.id = purchase_order_receipts.order_id
          AND p.company_id = holding_private.current_company_id()
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM public.purchase_orders p
        WHERE p.id = purchase_order_receipts.order_id
          AND p.company_id = holding_private.current_company_id()
    )
);

DROP POLICY IF EXISTS tenant_scope_purchase_order_returns ON purchase_order_returns;
CREATE POLICY tenant_scope_purchase_order_returns ON purchase_order_returns
USING (
    EXISTS (
        SELECT 1
        FROM public.purchase_order_receipts r
        JOIN public.purchase_orders p ON p.id = r.order_id
        WHERE r.id = purchase_order_returns.receipt_id
          AND p.company_id = holding_private.current_company_id()
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1
        FROM public.purchase_order_receipts r
        JOIN public.purchase_orders p ON p.id = r.order_id
        WHERE r.id = purchase_order_returns.receipt_id
          AND p.company_id = holding_private.current_company_id()
    )
);

DROP POLICY IF EXISTS tenant_scope_audit_events ON audit_events;
CREATE POLICY tenant_scope_audit_events ON audit_events
USING (company_id = holding_private.current_company_id())
WITH CHECK (company_id = holding_private.current_company_id());

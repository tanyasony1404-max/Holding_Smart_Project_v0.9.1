-- Tenant isolation through transaction-local, server-controlled context.
-- App endpoints must authorize company membership before querying tenant rows.

ALTER TABLE contracts ENABLE ROW LEVEL SECURITY;
ALTER TABLE contracts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_contracts ON contracts
USING (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
)
WITH CHECK (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
);

ALTER TABLE contract_templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE contract_templates FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_contract_templates ON contract_templates
USING (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
)
WITH CHECK (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
);

ALTER TABLE contract_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE contract_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_contract_versions ON contract_versions
USING (
    EXISTS (
        SELECT 1 FROM contracts c
        WHERE c.id = contract_versions.contract_id
          AND (
            c.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM contracts c
        WHERE c.id = contract_versions.contract_id
          AND (
            c.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
);

ALTER TABLE contract_approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE contract_approvals FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_contract_approvals ON contract_approvals
USING (
    EXISTS (
        SELECT 1 FROM contracts c
        WHERE c.id = contract_approvals.contract_id
          AND (
            c.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM contracts c
        WHERE c.id = contract_approvals.contract_id
          AND (
            c.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
);

ALTER TABLE suppliers ENABLE ROW LEVEL SECURITY;
ALTER TABLE suppliers FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_suppliers ON suppliers
USING (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
)
WITH CHECK (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
);

ALTER TABLE rfqs ENABLE ROW LEVEL SECURITY;
ALTER TABLE rfqs FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_rfqs ON rfqs
USING (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
)
WITH CHECK (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
);

ALTER TABLE rfq_invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE rfq_invitations FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_rfq_invitations ON rfq_invitations
USING (
    EXISTS (
        SELECT 1 FROM rfqs r
        WHERE r.id = rfq_invitations.rfq_id
          AND (
            r.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM rfqs r
        WHERE r.id = rfq_invitations.rfq_id
          AND (
            r.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
);

ALTER TABLE quotations ENABLE ROW LEVEL SECURITY;
ALTER TABLE quotations FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_quotations ON quotations
USING (
    EXISTS (
        SELECT 1 FROM rfqs r
        WHERE r.id = quotations.rfq_id
          AND (
            r.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM rfqs r
        WHERE r.id = quotations.rfq_id
          AND (
            r.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
);

ALTER TABLE purchase_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE purchase_orders FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_purchase_orders ON purchase_orders
USING (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
)
WITH CHECK (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
);

ALTER TABLE purchase_order_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE purchase_order_receipts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_purchase_order_receipts ON purchase_order_receipts
USING (
    EXISTS (
        SELECT 1 FROM purchase_orders p
        WHERE p.id = purchase_order_receipts.order_id
          AND (
            p.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM purchase_orders p
        WHERE p.id = purchase_order_receipts.order_id
          AND (
            p.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
);

ALTER TABLE purchase_order_returns ENABLE ROW LEVEL SECURITY;
ALTER TABLE purchase_order_returns FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_purchase_order_returns ON purchase_order_returns
USING (
    EXISTS (
        SELECT 1
        FROM purchase_order_receipts r
        JOIN purchase_orders p ON p.id = r.order_id
        WHERE r.id = purchase_order_returns.receipt_id
          AND (
            p.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1
        FROM purchase_order_receipts r
        JOIN purchase_orders p ON p.id = r.order_id
        WHERE r.id = purchase_order_returns.receipt_id
          AND (
            p.company_id = NULLIF(current_setting('holding.company_id', true), '')
            OR current_setting('holding.allow_unscoped', true) = 'true'
          )
    )
);

ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_audit_events ON audit_events
USING (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
)
WITH CHECK (
    company_id = NULLIF(current_setting('holding.company_id', true), '')
    OR current_setting('holding.allow_unscoped', true) = 'true'
);

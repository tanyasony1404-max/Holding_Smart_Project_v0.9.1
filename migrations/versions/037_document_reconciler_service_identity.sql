-- Dedicated, low-privilege identity for the document reconciliation worker.
-- This role is explicitly accepted only by document-reconciliation guards.
ALTER TABLE public.company_memberships
    DROP CONSTRAINT IF EXISTS company_memberships_role_check;

ALTER TABLE public.company_memberships
    ADD CONSTRAINT company_memberships_role_check
    CHECK (role IN (
        'user','specialist','manager','senior_manager','document_reconciler'
    ));

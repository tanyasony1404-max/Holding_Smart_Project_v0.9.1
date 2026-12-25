-- Add a dedicated, least-privilege company membership for OCR queue workers.
-- It remains below normal users in ROLE_LEVEL and cannot call specialist routes.
ALTER TABLE public.company_memberships
    DROP CONSTRAINT IF EXISTS company_memberships_role_check;

ALTER TABLE public.company_memberships
    ADD CONSTRAINT company_memberships_role_check
    CHECK (role IN (
        'user','specialist','manager','senior_manager',
        'document_reconciler','document_ocr_worker'
    ));

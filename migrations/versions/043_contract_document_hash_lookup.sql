-- Tenant-scoped exact-content lookup for the read-only duplicate preflight API.
-- The hash is over original plaintext bytes; no automatic merge or deletion occurs.
CREATE INDEX ix_contract_documents_company_sha_created
    ON public.contract_documents(company_id,sha256,created_at DESC,id DESC);

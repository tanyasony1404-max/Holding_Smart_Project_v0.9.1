-- Reserve a stable render timestamp before producing generated contract files.
-- This makes generated_at placeholders deterministic across retries and
-- concurrent requests that share the same Idempotency-Key.
CREATE TABLE public.document_generation_requests (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    contract_id BIGINT NOT NULL,
    version_number INTEGER NOT NULL CHECK (version_number > 0),
    operation_kind TEXT NOT NULL CHECK (
        operation_kind IN ('generate_docx', 'generate_pdf')
    ),
    idempotency_key TEXT NOT NULL CHECK (
        idempotency_key ~ '^[A-Za-z0-9._~:-]{16,128}$'
    ),
    request_fingerprint CHAR(64) NOT NULL CHECK (
        request_fingerprint ~ '^[0-9a-f]{64}$'
    ),
    rendered_at TIMESTAMPTZ NOT NULL,
    created_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_document_generation_request_version
        FOREIGN KEY (contract_id, version_number)
        REFERENCES public.contract_versions(contract_id, version_number)
        ON DELETE RESTRICT,
    CONSTRAINT uq_document_generation_request_key
        UNIQUE (company_id, created_by, operation_kind, idempotency_key)
);

CREATE INDEX ix_document_generation_requests_company_contract
    ON public.document_generation_requests(company_id, contract_id, created_at DESC);

ALTER TABLE public.document_generation_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_generation_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_document_generation_requests
    ON public.document_generation_requests
    USING (company_id = holding_private.current_company_id())
    WITH CHECK (company_id = holding_private.current_company_id());

CREATE OR REPLACE FUNCTION public.guard_document_generation_request_contract()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM public.contracts c
        JOIN public.contract_versions cv ON cv.contract_id = c.id
        WHERE c.id = NEW.contract_id
          AND c.company_id = NEW.company_id
          AND c.current_version = NEW.version_number
          AND cv.version_number = NEW.version_number
    ) THEN
        RAISE EXCEPTION 'document generation reservation must match a company contract version'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_document_generation_requests_contract_guard
BEFORE INSERT ON public.document_generation_requests
FOR EACH ROW EXECUTE FUNCTION public.guard_document_generation_request_contract();

CREATE OR REPLACE FUNCTION public.prevent_document_generation_request_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'document generation request reservations are immutable'
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$;
CREATE TRIGGER trg_document_generation_requests_no_update
BEFORE UPDATE OR DELETE ON public.document_generation_requests
FOR EACH ROW EXECUTE FUNCTION public.prevent_document_generation_request_mutation();

GRANT SELECT, INSERT ON public.document_generation_requests TO holding_app;
REVOKE UPDATE, DELETE ON public.document_generation_requests FROM PUBLIC, holding_app;

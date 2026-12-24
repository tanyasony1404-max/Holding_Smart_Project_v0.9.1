-- Tenant-scoped OCR/extraction job and human-review provenance.
-- The original encrypted contract document remains immutable; extracted output
-- is a separate derived record and is not searchable until explicitly approved.
CREATE TABLE public.document_extraction_jobs (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    contract_id BIGINT NOT NULL,
    version_number INTEGER NOT NULL CHECK (version_number > 0),
    document_id TEXT NOT NULL
        REFERENCES public.contract_documents(id) ON DELETE RESTRICT,
    source_sha256 CHAR(64) NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
    engine_id TEXT NOT NULL CHECK (engine_id = 'tesseract'),
    languages TEXT NOT NULL CHECK (languages IN ('fas','eng','fas+eng')),
    idempotency_key TEXT NOT NULL
        CHECK (idempotency_key ~ '^[A-Za-z0-9._~:-]{16,128}$'),
    requested_by TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'QUEUED'
        CHECK (state IN ('QUEUED','RUNNING','REVIEW_REQUIRED','FAILED')),
    lease_owner TEXT,
    lease_expires_at TIMESTAMPTZ,
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    engine_version TEXT,
    extracted_text_ciphertext BYTEA CHECK (
        extracted_text_ciphertext IS NULL OR octet_length(extracted_text_ciphertext) <= 1000028
    ),
    extracted_text_sha256 CHAR(64)
        CHECK (extracted_text_sha256 IS NULL OR extracted_text_sha256 ~ '^[0-9a-f]{64}$'),
    average_confidence DOUBLE PRECISION CHECK (
        average_confidence IS NULL OR (average_confidence >= 0 AND average_confidence <= 100)
    ),
    pages_processed INTEGER CHECK (
        pages_processed IS NULL OR (pages_processed >= 1 AND pages_processed <= 500)
    ),
    error_code TEXT,
    review_status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (review_status IN ('PENDING','APPROVED','REJECTED')),
    reviewed_text_ciphertext BYTEA CHECK (
        reviewed_text_ciphertext IS NULL OR octet_length(reviewed_text_ciphertext) <= 1000028
    ),
    reviewed_text_sha256 CHAR(64)
        CHECK (reviewed_text_sha256 IS NULL OR reviewed_text_sha256 ~ '^[0-9a-f]{64}$'),
    reviewed_by TEXT,
    reviewed_at TIMESTAMPTZ,
    review_note TEXT CHECK (review_note IS NULL OR char_length(review_note) <= 2000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    CONSTRAINT uq_document_extraction_idempotency
        UNIQUE(company_id,document_id,idempotency_key),
    CONSTRAINT fk_document_extraction_version
        FOREIGN KEY(contract_id,version_number)
        REFERENCES public.contract_versions(contract_id,version_number)
        ON DELETE RESTRICT,
    CONSTRAINT ck_document_extraction_result_state CHECK (
        (state='REVIEW_REQUIRED' AND extracted_text_ciphertext IS NOT NULL
            AND extracted_text_sha256 IS NOT NULL AND completed_at IS NOT NULL)
        OR state<>'REVIEW_REQUIRED'
    ),
    CONSTRAINT ck_document_extraction_review_state CHECK (
        (review_status='PENDING' AND reviewed_text_ciphertext IS NULL
            AND reviewed_text_sha256 IS NULL AND reviewed_by IS NULL AND reviewed_at IS NULL)
        OR (review_status='APPROVED' AND state='REVIEW_REQUIRED'
            AND reviewed_text_ciphertext IS NOT NULL AND reviewed_text_sha256 IS NOT NULL
            AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
        OR (review_status='REJECTED' AND state='REVIEW_REQUIRED'
            AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
    )
);

CREATE INDEX ix_document_extraction_queue
    ON public.document_extraction_jobs(state,lease_expires_at,created_at);
CREATE INDEX ix_document_extraction_company_contract
    ON public.document_extraction_jobs(company_id,contract_id,document_id,created_at DESC);

CREATE OR REPLACE FUNCTION public.guard_document_extraction_job()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.state <> 'QUEUED'
           OR NEW.review_status <> 'PENDING'
           OR NEW.attempt_count <> 0
           OR NEW.lease_owner IS NOT NULL
           OR NEW.lease_expires_at IS NOT NULL
           OR NEW.engine_version IS NOT NULL
           OR NEW.extracted_text_ciphertext IS NOT NULL
           OR NEW.extracted_text_sha256 IS NOT NULL
           OR NEW.average_confidence IS NOT NULL
           OR NEW.pages_processed IS NOT NULL
           OR NEW.error_code IS NOT NULL
           OR NEW.reviewed_text_ciphertext IS NOT NULL
           OR NEW.reviewed_text_sha256 IS NOT NULL
           OR NEW.reviewed_by IS NOT NULL
           OR NEW.reviewed_at IS NOT NULL
           OR NEW.review_note IS NOT NULL
           OR NEW.started_at IS NOT NULL
           OR NEW.completed_at IS NOT NULL THEN
            RAISE EXCEPTION 'document extraction jobs must begin in the queued, unreviewed state'
                USING ERRCODE='check_violation';
        END IF;
        IF NOT EXISTS (
            SELECT 1
            FROM public.contract_documents d
            WHERE d.id=NEW.document_id
              AND d.company_id=NEW.company_id
              AND d.contract_id=NEW.contract_id
              AND d.version_number=NEW.version_number
              AND d.sha256=NEW.source_sha256
        ) THEN
            RAISE EXCEPTION 'document extraction source identity does not match the immutable document'
                USING ERRCODE='foreign_key_violation';
        END IF;
        RETURN NEW;
    END IF;

    IF ROW(
        NEW.id,NEW.company_id,NEW.contract_id,NEW.version_number,NEW.document_id,
        NEW.source_sha256,NEW.engine_id,NEW.languages,NEW.idempotency_key,
        NEW.requested_by,NEW.created_at
    ) IS DISTINCT FROM ROW(
        OLD.id,OLD.company_id,OLD.contract_id,OLD.version_number,OLD.document_id,
        OLD.source_sha256,OLD.engine_id,OLD.languages,OLD.idempotency_key,
        OLD.requested_by,OLD.created_at
    ) THEN
        RAISE EXCEPTION 'document extraction identity is immutable'
            USING ERRCODE='integrity_constraint_violation';
    END IF;

    IF NEW.attempt_count < OLD.attempt_count THEN
        RAISE EXCEPTION 'document extraction attempt count cannot decrease'
            USING ERRCODE='check_violation';
    END IF;

    IF NEW.state IS DISTINCT FROM OLD.state AND NOT (
        (OLD.state='QUEUED' AND NEW.state IN ('RUNNING','FAILED'))
        OR (OLD.state='RUNNING' AND NEW.state IN ('RUNNING','REVIEW_REQUIRED','FAILED'))
    ) THEN
        RAISE EXCEPTION 'invalid document extraction state transition: % -> %',
            OLD.state,NEW.state USING ERRCODE='check_violation';
    END IF;

    IF ROW(
        NEW.engine_version,NEW.extracted_text_ciphertext,NEW.extracted_text_sha256,
        NEW.average_confidence,NEW.pages_processed
    ) IS DISTINCT FROM ROW(
        OLD.engine_version,OLD.extracted_text_ciphertext,OLD.extracted_text_sha256,
        OLD.average_confidence,OLD.pages_processed
    ) AND NOT (
        OLD.state='RUNNING' AND NEW.state='REVIEW_REQUIRED'
    ) THEN
        RAISE EXCEPTION 'extraction result may only be written by a claimed worker'
            USING ERRCODE='integrity_constraint_violation';
    END IF;

    IF ROW(NEW.error_code,NEW.completed_at)
       IS DISTINCT FROM ROW(OLD.error_code,OLD.completed_at)
       AND NOT (OLD.state='RUNNING' AND NEW.state IN ('REVIEW_REQUIRED','FAILED')) THEN
        RAISE EXCEPTION 'extraction completion metadata may only be written by a claimed worker'
            USING ERRCODE='integrity_constraint_violation';
    END IF;

    IF OLD.extracted_text_ciphertext IS NOT NULL
       AND ROW(NEW.extracted_text_ciphertext,NEW.extracted_text_sha256)
           IS DISTINCT FROM ROW(OLD.extracted_text_ciphertext,OLD.extracted_text_sha256) THEN
        RAISE EXCEPTION 'raw extraction output is immutable'
            USING ERRCODE='integrity_constraint_violation';
    END IF;

    IF ROW(NEW.lease_owner,NEW.lease_expires_at)
       IS DISTINCT FROM ROW(OLD.lease_owner,OLD.lease_expires_at)
       AND NOT (
           NEW.state='RUNNING'
           OR (OLD.state='RUNNING' AND NEW.state IN ('REVIEW_REQUIRED','FAILED'))
       ) THEN
        RAISE EXCEPTION 'document extraction lease can only change while claiming or completing work'
            USING ERRCODE='integrity_constraint_violation';
    END IF;

    IF NEW.review_status IS DISTINCT FROM OLD.review_status AND NOT (
        OLD.review_status='PENDING' AND NEW.review_status IN ('APPROVED','REJECTED')
        AND OLD.state='REVIEW_REQUIRED'
    ) THEN
        RAISE EXCEPTION 'document extraction review is a one-way decision'
            USING ERRCODE='check_violation';
    END IF;

    IF ROW(
        NEW.reviewed_text_ciphertext,NEW.reviewed_text_sha256,NEW.reviewed_by,
        NEW.reviewed_at,NEW.review_note
    ) IS DISTINCT FROM ROW(
        OLD.reviewed_text_ciphertext,OLD.reviewed_text_sha256,OLD.reviewed_by,
        OLD.reviewed_at,OLD.review_note
    ) AND NOT (
        OLD.state='REVIEW_REQUIRED' AND OLD.review_status='PENDING'
        AND NEW.review_status IN ('APPROVED','REJECTED')
    ) THEN
        RAISE EXCEPTION 'human review can only be recorded once for a completed extraction'
            USING ERRCODE='integrity_constraint_violation';
    END IF;

    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_document_extraction_job_guard
BEFORE INSERT OR UPDATE ON public.document_extraction_jobs
FOR EACH ROW EXECUTE FUNCTION public.guard_document_extraction_job();

CREATE OR REPLACE FUNCTION public.prevent_document_extraction_job_delete()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'document extraction provenance is append-only'
        USING ERRCODE='integrity_constraint_violation';
END;
$$;

CREATE TRIGGER trg_document_extraction_job_no_delete
BEFORE DELETE ON public.document_extraction_jobs
FOR EACH ROW EXECUTE FUNCTION public.prevent_document_extraction_job_delete();

ALTER TABLE public.document_extraction_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_extraction_jobs FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_scope_document_extraction_jobs
    ON public.document_extraction_jobs
    USING (company_id = holding_private.current_company_id())
    WITH CHECK (company_id = holding_private.current_company_id());

REVOKE DELETE ON public.document_extraction_jobs FROM PUBLIC;
REVOKE DELETE ON public.document_extraction_jobs FROM holding_app;

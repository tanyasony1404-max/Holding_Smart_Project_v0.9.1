-- Durable state ledger for encrypted document writes.
-- The filesystem and PostgreSQL are not one atomic transaction. This row
-- records enough immutable identity and hashes for a later reconciler to
-- decide whether an object can be finalized, cleaned up, or quarantined.

CREATE TABLE public.document_write_intents (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    contract_id BIGINT NOT NULL,
    version_number INTEGER NOT NULL CHECK (version_number > 0),
    document_id TEXT NOT NULL UNIQUE,
    object_key TEXT NOT NULL UNIQUE,
    operation_kind TEXT NOT NULL CHECK (
        operation_kind IN ('upload', 'generate_docx', 'generate_pdf')
    ),
    idempotency_key TEXT CHECK (
        idempotency_key IS NULL OR idempotency_key ~ '^[A-Za-z0-9._~:-]{16,128}
        CHECK (request_fingerprint ~ '^[0-9a-f]{64}$'),
    plaintext_sha256 CHAR(64) NOT NULL
        CHECK (plaintext_sha256 ~ '^[0-9a-f]{64}$'),
    ciphertext_sha256 CHAR(64)
        CHECK (ciphertext_sha256 IS NULL OR ciphertext_sha256 ~ '^[0-9a-f]{64}$'),
    size_bytes BIGINT NOT NULL CHECK (size_bytes > 0 AND size_bytes <= 10485760),
    media_type TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    created_by TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'PREPARED' CHECK (
        state IN (
            'PREPARED','OBJECT_WRITTEN','COMMITTED',
            'CLEANUP_PENDING','QUARANTINED','FAILED'
        )
    ),
    lease_owner TEXT,
    lease_expires_at TIMESTAMPTZ,
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_error_code TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    committed_at TIMESTAMPTZ,
    CONSTRAINT fk_document_write_intent_version
        FOREIGN KEY(contract_id,version_number)
        REFERENCES public.contract_versions(contract_id,version_number)
        ON DELETE RESTRICT,
    CONSTRAINT uq_document_write_intent_request
        UNIQUE(company_id,created_by,operation_kind,idempotency_key),
    CONSTRAINT ck_document_write_intent_ciphertext_state
        CHECK (state NOT IN ('OBJECT_WRITTEN','COMMITTED') OR ciphertext_sha256 IS NOT NULL),
    CONSTRAINT ck_document_write_intent_commit_timestamp
        CHECK ((state = 'COMMITTED' AND committed_at IS NOT NULL)
            OR (state <> 'COMMITTED' AND committed_at IS NULL))
);

CREATE INDEX ix_document_write_intents_pending
    ON public.document_write_intents(state,next_attempt_at,created_at)
    WHERE state IN ('PREPARED','OBJECT_WRITTEN','CLEANUP_PENDING');

CREATE INDEX ix_document_write_intents_company_contract
    ON public.document_write_intents(company_id,contract_id,created_at DESC);

ALTER TABLE public.document_write_intents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_write_intents FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_scope_document_write_intents
    ON public.document_write_intents
    USING (company_id = holding_private.current_company_id())
    WITH CHECK (company_id = holding_private.current_company_id());

CREATE OR REPLACE FUNCTION public.guard_document_write_intent_update()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF ROW(
        NEW.id, NEW.company_id, NEW.contract_id, NEW.version_number,
        NEW.document_id, NEW.object_key, NEW.operation_kind,
        NEW.idempotency_key, NEW.request_fingerprint, NEW.plaintext_sha256,
        NEW.size_bytes, NEW.media_type, NEW.original_filename, NEW.created_by,
        NEW.created_at
    ) IS DISTINCT FROM ROW(
        OLD.id, OLD.company_id, OLD.contract_id, OLD.version_number,
        OLD.document_id, OLD.object_key, OLD.operation_kind,
        OLD.idempotency_key, OLD.request_fingerprint, OLD.plaintext_sha256,
        OLD.size_bytes, OLD.media_type, OLD.original_filename, OLD.created_by,
        OLD.created_at
    ) THEN
        RAISE EXCEPTION 'document write intent identity is immutable'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    IF NEW.state IS DISTINCT FROM OLD.state AND NOT (
        (OLD.state = 'PREPARED' AND NEW.state IN (
            'OBJECT_WRITTEN','CLEANUP_PENDING','QUARANTINED','FAILED'
        ))
        OR (OLD.state = 'OBJECT_WRITTEN' AND NEW.state IN (
            'COMMITTED','CLEANUP_PENDING','QUARANTINED','FAILED'
        ))
        OR (OLD.state = 'CLEANUP_PENDING' AND NEW.state IN (
            'FAILED','QUARANTINED'
        ))
    ) THEN
        RAISE EXCEPTION 'invalid document write intent state transition: % -> %',
            OLD.state, NEW.state
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.state = 'COMMITTED' AND NEW.committed_at IS NULL THEN
        NEW.committed_at := CURRENT_TIMESTAMP;
    END IF;
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_document_write_intents_guard_update
BEFORE UPDATE ON public.document_write_intents
FOR EACH ROW EXECUTE FUNCTION public.guard_document_write_intent_update();

ALTER TABLE public.contract_documents
    ADD COLUMN intent_id TEXT
    REFERENCES public.document_write_intents(id)
    ON DELETE RESTRICT;

CREATE UNIQUE INDEX uq_contract_documents_intent_id
    ON public.contract_documents(intent_id)
    WHERE intent_id IS NOT NULL;

REVOKE DELETE ON public.document_write_intents FROM PUBLIC;
REVOKE DELETE ON public.document_write_intents FROM holding_app;

CREATE OR REPLACE FUNCTION public.prevent_document_write_intent_delete()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'document write intent history is immutable'
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$;

CREATE TRIGGER trg_document_write_intents_no_delete
BEFORE DELETE ON public.document_write_intents
FOR EACH ROW EXECUTE FUNCTION public.prevent_document_write_intent_delete();

    ),
    request_fingerprint CHAR(64) NOT NULL
        CHECK (request_fingerprint ~ '^[0-9a-f]{64}$'),
    plaintext_sha256 CHAR(64) NOT NULL
        CHECK (plaintext_sha256 ~ '^[0-9a-f]{64}$'),
    ciphertext_sha256 CHAR(64)
        CHECK (ciphertext_sha256 IS NULL OR ciphertext_sha256 ~ '^[0-9a-f]{64}$'),
    size_bytes BIGINT NOT NULL CHECK (size_bytes > 0 AND size_bytes <= 10485760),
    media_type TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    created_by TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'PREPARED' CHECK (
        state IN (
            'PREPARED','OBJECT_WRITTEN','COMMITTED',
            'CLEANUP_PENDING','QUARANTINED','FAILED'
        )
    ),
    lease_owner TEXT,
    lease_expires_at TIMESTAMPTZ,
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_error_code TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    committed_at TIMESTAMPTZ,
    CONSTRAINT fk_document_write_intent_version
        FOREIGN KEY(contract_id,version_number)
        REFERENCES public.contract_versions(contract_id,version_number)
        ON DELETE RESTRICT,
    CONSTRAINT uq_document_write_intent_request
        UNIQUE(company_id,created_by,operation_kind,idempotency_key)
);

CREATE INDEX ix_document_write_intents_pending
    ON public.document_write_intents(state,next_attempt_at,created_at)
    WHERE state IN ('PREPARED','OBJECT_WRITTEN','CLEANUP_PENDING');

CREATE INDEX ix_document_write_intents_company_contract
    ON public.document_write_intents(company_id,contract_id,created_at DESC);

ALTER TABLE public.document_write_intents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_write_intents FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_scope_document_write_intents
    ON public.document_write_intents
    USING (company_id = holding_private.current_company_id())
    WITH CHECK (company_id = holding_private.current_company_id());

CREATE OR REPLACE FUNCTION public.guard_document_write_intent_update()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF ROW(
        NEW.id, NEW.company_id, NEW.contract_id, NEW.version_number,
        NEW.document_id, NEW.object_key, NEW.operation_kind,
        NEW.idempotency_key, NEW.request_fingerprint, NEW.plaintext_sha256,
        NEW.size_bytes, NEW.media_type, NEW.original_filename, NEW.created_by,
        NEW.created_at
    ) IS DISTINCT FROM ROW(
        OLD.id, OLD.company_id, OLD.contract_id, OLD.version_number,
        OLD.document_id, OLD.object_key, OLD.operation_kind,
        OLD.idempotency_key, OLD.request_fingerprint, OLD.plaintext_sha256,
        OLD.size_bytes, OLD.media_type, OLD.original_filename, OLD.created_by,
        OLD.created_at
    ) THEN
        RAISE EXCEPTION 'document write intent identity is immutable'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    IF NEW.state IS DISTINCT FROM OLD.state AND NOT (
        (OLD.state = 'PREPARED' AND NEW.state IN (
            'OBJECT_WRITTEN','CLEANUP_PENDING','QUARANTINED','FAILED'
        ))
        OR (OLD.state = 'OBJECT_WRITTEN' AND NEW.state IN (
            'COMMITTED','CLEANUP_PENDING','QUARANTINED','FAILED'
        ))
        OR (OLD.state = 'CLEANUP_PENDING' AND NEW.state IN (
            'FAILED','QUARANTINED'
        ))
    ) THEN
        RAISE EXCEPTION 'invalid document write intent state transition: % -> %',
            OLD.state, NEW.state
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.state = 'COMMITTED' AND NEW.committed_at IS NULL THEN
        NEW.committed_at := CURRENT_TIMESTAMP;
    END IF;
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_document_write_intents_guard_update
BEFORE UPDATE ON public.document_write_intents
FOR EACH ROW EXECUTE FUNCTION public.guard_document_write_intent_update();

ALTER TABLE public.contract_documents
    ADD COLUMN intent_id TEXT
    REFERENCES public.document_write_intents(id)
    ON DELETE RESTRICT;

CREATE UNIQUE INDEX uq_contract_documents_intent_id
    ON public.contract_documents(intent_id)
    WHERE intent_id IS NOT NULL;

REVOKE DELETE ON public.document_write_intents FROM PUBLIC;
REVOKE DELETE ON public.document_write_intents FROM holding_app;

CREATE OR REPLACE FUNCTION public.prevent_document_write_intent_delete()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'document write intent history is immutable'
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$;

CREATE TRIGGER trg_document_write_intents_no_delete
BEFORE DELETE ON public.document_write_intents
FOR EACH ROW EXECUTE FUNCTION public.prevent_document_write_intent_delete();

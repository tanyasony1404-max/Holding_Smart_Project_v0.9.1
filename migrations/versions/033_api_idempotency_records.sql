-- Transaction-scoped idempotency for write operations.
-- The reservation and completed response are committed atomically with the business write.
CREATE TABLE public.api_idempotency_records (
    company_id TEXT NOT NULL,
    actor_id BIGINT NOT NULL CHECK (actor_id >= 0),
    operation TEXT NOT NULL CHECK (length(operation) BETWEEN 1 AND 160),
    idempotency_key TEXT NOT NULL
        CHECK (idempotency_key ~ '^[A-Za-z0-9._~:-]{16,128}$'),
    request_hash CHAR(64) NOT NULL
        CHECK (request_hash ~ '^[0-9a-f]{64}$'),
    response_status SMALLINT
        CHECK (response_status BETWEEN 100 AND 599),
    response_body TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT pk_api_idempotency_records
        PRIMARY KEY(company_id,actor_id,operation,idempotency_key),
    CONSTRAINT ck_api_idempotency_response_pair
        CHECK (
            (response_status IS NULL AND response_body IS NULL)
            OR (response_status IS NOT NULL AND response_body IS NOT NULL)
        )
);

CREATE INDEX ix_api_idempotency_expiry
    ON public.api_idempotency_records(company_id,expires_at);

ALTER TABLE public.api_idempotency_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.api_idempotency_records FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_scope_api_idempotency_records
    ON public.api_idempotency_records
    USING (
        company_id = holding_private.current_company_id()
        AND actor_id = holding_private.current_authenticated_user_id()
    )
    WITH CHECK (
        company_id = holding_private.current_company_id()
        AND actor_id = holding_private.current_authenticated_user_id()
    );

GRANT SELECT, INSERT, UPDATE, DELETE
    ON public.api_idempotency_records TO holding_app;

-- Company-scoped, append-only document retention policy history and review events.
-- This migration deliberately introduces no object deletion function or worker.

CREATE TABLE public.document_retention_policies (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    grace_period_days INTEGER NOT NULL CHECK (grace_period_days BETWEEN 1 AND 36500),
    reason TEXT NOT NULL CHECK (length(btrim(reason)) BETWEEN 10 AND 500),
    created_by BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX ix_document_retention_policies_latest
    ON public.document_retention_policies(company_id,created_at DESC,id DESC);
ALTER TABLE public.document_retention_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_retention_policies FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_document_retention_policies
    ON public.document_retention_policies
    USING (company_id = holding_private.current_company_id())
    WITH CHECK (company_id = holding_private.current_company_id());

CREATE TABLE public.document_cleanup_review_events (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    intent_id TEXT NOT NULL REFERENCES public.document_write_intents(id) ON DELETE RESTRICT,
    action TEXT NOT NULL CHECK (action IN ('OPENED','HOLD_PLACED','HOLD_RELEASED','RETAINED')),
    reason TEXT NOT NULL CHECK (length(btrim(reason)) BETWEEN 10 AND 500),
    actor_user_id BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX ix_document_cleanup_review_events_latest
    ON public.document_cleanup_review_events(company_id,intent_id,created_at DESC,id DESC);
ALTER TABLE public.document_cleanup_review_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_cleanup_review_events FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_document_cleanup_review_events
    ON public.document_cleanup_review_events
    USING (company_id = holding_private.current_company_id())
    WITH CHECK (company_id = holding_private.current_company_id());

CREATE OR REPLACE FUNCTION public.prevent_document_retention_policy_mutation()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'document retention policy history is immutable'
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$;
CREATE TRIGGER trg_document_retention_policies_no_update
BEFORE UPDATE OR DELETE ON public.document_retention_policies
FOR EACH ROW EXECUTE FUNCTION public.prevent_document_retention_policy_mutation();

CREATE OR REPLACE FUNCTION public.guard_document_cleanup_review_event()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
    intent_row RECORD;
    latest_action TEXT;
BEGIN
    SELECT id,company_id,document_id,object_key,state
      INTO intent_row
      FROM public.document_write_intents
     WHERE id=NEW.intent_id AND company_id=NEW.company_id
     FOR UPDATE;
    IF NOT FOUND OR intent_row.state <> 'CLEANUP_PENDING' THEN
        RAISE EXCEPTION 'cleanup review requires a tenant-matched CLEANUP_PENDING intent'
            USING ERRCODE = 'check_violation';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.contract_documents d
         WHERE d.company_id=NEW.company_id
           AND (d.intent_id=NEW.intent_id OR d.object_key=intent_row.object_key
                OR d.id=intent_row.document_id)
    ) THEN
        RAISE EXCEPTION 'document metadata reference prevents cleanup review'
            USING ERRCODE = 'check_violation';
    END IF;

    SELECT action INTO latest_action
      FROM public.document_cleanup_review_events
     WHERE company_id=NEW.company_id AND intent_id=NEW.intent_id
     ORDER BY created_at DESC,id DESC LIMIT 1;

    IF NEW.action='OPENED' THEN
        IF latest_action IS NOT NULL THEN
            RAISE EXCEPTION 'cleanup review was already opened' USING ERRCODE='check_violation';
        END IF;
    ELSIF NEW.action='HOLD_PLACED' THEN
        IF latest_action NOT IN ('OPENED','HOLD_RELEASED') OR latest_action IS NULL THEN
            RAISE EXCEPTION 'cleanup review cannot be placed on hold from its current state' USING ERRCODE='check_violation';
        END IF;
    ELSIF NEW.action='HOLD_RELEASED' THEN
        IF latest_action IS DISTINCT FROM 'HOLD_PLACED' THEN
            RAISE EXCEPTION 'cleanup review is not on hold' USING ERRCODE='check_violation';
        END IF;
    ELSIF NEW.action='RETAINED' THEN
        IF latest_action NOT IN ('OPENED','HOLD_PLACED','HOLD_RELEASED') OR latest_action IS NULL THEN
            RAISE EXCEPTION 'cleanup review cannot be retained from its current state' USING ERRCODE='check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_document_cleanup_review_events_guard_insert
BEFORE INSERT ON public.document_cleanup_review_events
FOR EACH ROW EXECUTE FUNCTION public.guard_document_cleanup_review_event();

CREATE OR REPLACE FUNCTION public.prevent_document_cleanup_review_event_mutation()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'document cleanup review history is immutable'
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$;
CREATE TRIGGER trg_document_cleanup_review_events_no_update
BEFORE UPDATE OR DELETE ON public.document_cleanup_review_events
FOR EACH ROW EXECUTE FUNCTION public.prevent_document_cleanup_review_event_mutation();

GRANT SELECT, INSERT ON public.document_retention_policies,
    public.document_cleanup_review_events TO holding_app;
REVOKE UPDATE, DELETE ON public.document_retention_policies,
    public.document_cleanup_review_events FROM PUBLIC, holding_app;

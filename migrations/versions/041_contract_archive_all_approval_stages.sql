-- Enforce the complete, append-only approval-stage ledger at the database archive boundary.
-- The status columns alone are not proof that legal, finance and executive approved
-- the exact version being archived.
CREATE OR REPLACE FUNCTION guard_contract_archive_all_approval_stages()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public, holding_private
AS $archive_stage_guard$
BEGIN
    IF NEW.archive_status='archived'
       AND OLD.archive_status IS DISTINCT FROM 'archived'
       AND NEW.status='approved'
       AND NEW.approved_version IS NOT NULL
       AND NEW.approved_version=NEW.current_version THEN
        IF EXISTS (
            SELECT required.stage
            FROM (VALUES ('legal'), ('finance'), ('executive')) AS required(stage)
            WHERE NOT EXISTS (
                SELECT 1
                FROM public.contract_approvals a
                WHERE a.contract_id=NEW.id
                  AND a.version_number=NEW.current_version
                  AND a.stage=required.stage
                  AND a.decision='approved'
            )
        ) THEN
            RAISE EXCEPTION
                'contract archive requires approved legal, finance, and executive stages for the current version'
                USING ERRCODE='check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$archive_stage_guard$;

CREATE TRIGGER trg_contracts_archive_all_approval_stages_gate
BEFORE UPDATE OF archive_status ON public.contracts
FOR EACH ROW EXECUTE FUNCTION guard_contract_archive_all_approval_stages();

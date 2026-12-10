-- Receiving inspection disposition. Historical receipt lines remain accepted;
-- new receipt lines are explicitly created as pending by the application.
ALTER TABLE purchase_order_receipt_items
    ADD COLUMN quality_status TEXT NOT NULL DEFAULT 'accepted',
    ADD COLUMN quality_note TEXT NOT NULL DEFAULT '',
    ADD COLUMN quality_inspected_by TEXT,
    ADD COLUMN quality_inspected_at TIMESTAMPTZ;

ALTER TABLE purchase_order_receipt_items
    ADD CONSTRAINT ck_receipt_item_quality_status
    CHECK (quality_status IN ('pending','accepted','quarantined','rejected'));

ALTER TABLE purchase_order_receipt_items
    ADD CONSTRAINT ck_receipt_item_quality_disposition_note
    CHECK (quality_status NOT IN ('quarantined','rejected') OR length(btrim(quality_note)) > 0);

CREATE INDEX ix_receipt_items_quality_status
    ON purchase_order_receipt_items(order_id,quality_status,receipt_id);

-- Keep quality state constrained even for writes that bypass the API.
CREATE OR REPLACE FUNCTION validate_receipt_item_quality_update()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
    IF NEW.quality_status IS DISTINCT FROM OLD.quality_status THEN
        IF OLD.quality_status = 'rejected' THEN
            RAISE EXCEPTION 'rejected receipt item quality status is terminal'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.quality_status NOT IN ('accepted','quarantined','rejected') THEN
            RAISE EXCEPTION 'invalid receipt item quality transition'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.quality_status IN ('quarantined','rejected')
           AND length(btrim(NEW.quality_note)) = 0 THEN
            RAISE EXCEPTION 'quality note is required for quarantine or rejection'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.quality_inspected_at IS NULL OR NEW.quality_inspected_by IS NULL THEN
            RAISE EXCEPTION 'quality inspection identity and timestamp are required'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_validate_receipt_item_quality_update
BEFORE UPDATE OF quality_status,quality_note,quality_inspected_by,quality_inspected_at
ON purchase_order_receipt_items
FOR EACH ROW EXECUTE FUNCTION validate_receipt_item_quality_update();

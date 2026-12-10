-- A receipt line must have a final inspection disposition before it can be
-- returned to the supplier. Rejected goods may be returned; quarantined and
-- pending goods must first be explicitly accepted or rejected.
CREATE OR REPLACE FUNCTION validate_purchase_order_return_quality_disposition()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_quality_status TEXT;
BEGIN
    SELECT quality_status
      INTO v_quality_status
      FROM public.purchase_order_receipt_items
     WHERE id=NEW.receipt_item_id
       AND order_id=NEW.order_id
     FOR UPDATE;

    IF v_quality_status IS NULL
       OR v_quality_status NOT IN ('accepted','rejected') THEN
        RAISE EXCEPTION 'supplier return requires an accepted or rejected quality disposition'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_validate_purchase_order_return_quality_disposition
BEFORE INSERT ON purchase_order_return_items
FOR EACH ROW EXECUTE FUNCTION validate_purchase_order_return_quality_disposition();

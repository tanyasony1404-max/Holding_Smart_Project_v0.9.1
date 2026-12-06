-- Enforce one award/purchase order per quotation even under concurrent API requests.
DO $$
BEGIN
    IF EXISTS (
        SELECT quotation_id
        FROM purchase_orders
        WHERE quotation_id IS NOT NULL
        GROUP BY quotation_id
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION
            'multiple purchase orders already reference the same quotation; reconcile duplicates before applying migration 007';
    END IF;
END;
$$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_purchase_orders_quotation
    ON purchase_orders(quotation_id)
    WHERE quotation_id IS NOT NULL;

"""Commercial affairs services with company membership and role enforcement.

Authentication is required when HOLDING_SMART_ENV=production or
HOLDING_SMART_AUTH_REQUIRED=true. Development mode remains intentionally open
for local sample data only.
"""
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from .database import connect, is_postgres
from .auth import authorize_company, current_actor_optional
from .audit import write_audit_fail_closed as write_audit
from .idempotency import _claim_idempotency, _complete_idempotency

router = APIRouter(prefix="/api/commercial", tags=["commercial-affairs"])


def _set_catalog_page_headers(
    response: Response, total: int, limit: int, offset: int, row_count: int
) -> None:
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page-Limit"] = str(limit)
    response.headers["X-Page-Offset"] = str(offset)
    response.headers["X-Has-More"] = "true" if offset + row_count < total else "false"


def initialize_commercial() -> None:
    if is_postgres():
        return
    with connect() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS api_idempotency_records (
                company_id TEXT NOT NULL,
                actor_id INTEGER NOT NULL CHECK(actor_id >= 0),
                operation TEXT NOT NULL,
                idempotency_key TEXT NOT NULL CHECK(length(idempotency_key) BETWEEN 16 AND 128),
                request_hash TEXT NOT NULL CHECK(length(request_hash)=64),
                response_status INTEGER CHECK(response_status BETWEEN 100 AND 599),
                response_body TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT NOT NULL,
                PRIMARY KEY(company_id,actor_id,operation,idempotency_key),
                CHECK(
                    (response_status IS NULL AND response_body IS NULL)
                    OR (response_status IS NOT NULL AND response_body IS NOT NULL)
                )
            )"""
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS ix_api_idempotency_expiry "
            "ON api_idempotency_records(company_id,expires_at)"
        )
        db.executescript("""
        CREATE TABLE IF NOT EXISTS warehouses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            warehouse_code TEXT NOT NULL,
            name TEXT NOT NULL,
            location TEXT NOT NULL DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
            is_default INTEGER NOT NULL DEFAULT 0 CHECK(is_default IN (0,1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, warehouse_code)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS ux_warehouses_company_default
            ON warehouses(company_id) WHERE is_default=1;
        CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            supplier_code TEXT NOT NULL,
            name TEXT NOT NULL,
            national_id TEXT NOT NULL DEFAULT '',
            contact_name TEXT NOT NULL DEFAULT '',
            email TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','inactive')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, supplier_code)
        );
        CREATE TABLE IF NOT EXISTS rfqs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            rfq_number TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            contract_id INTEGER REFERENCES contracts(id) ON DELETE RESTRICT,
            response_due_date TEXT,
            status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','closed','awarded','cancelled')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, rfq_number)
        );
        CREATE TABLE IF NOT EXISTS rfq_invitations (
            rfq_id INTEGER NOT NULL REFERENCES rfqs(id),
            supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
            PRIMARY KEY(rfq_id, supplier_id)
        );
        CREATE TABLE IF NOT EXISTS quotations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rfq_id INTEGER NOT NULL REFERENCES rfqs(id),
            supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
            amount_minor INTEGER NOT NULL CHECK(amount_minor >= 0),
            currency TEXT NOT NULL DEFAULT 'IRR',
            delivery_days INTEGER NOT NULL CHECK(delivery_days >= 0),
            notes TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN ('submitted','withdrawn')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(rfq_id, supplier_id)
        );
        CREATE TABLE IF NOT EXISTS purchase_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            po_number TEXT NOT NULL,
            rfq_id INTEGER REFERENCES rfqs(id),
            supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
            quotation_id INTEGER REFERENCES quotations(id),
            amount_minor INTEGER NOT NULL CHECK(amount_minor >= 0),
            currency TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','issued','received','cancelled')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, po_number)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS ux_purchase_order_quotation
            ON purchase_orders(quotation_id) WHERE quotation_id IS NOT NULL;
        CREATE TABLE IF NOT EXISTS rfq_award_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            rfq_id INTEGER NOT NULL REFERENCES rfqs(id) ON DELETE RESTRICT,
            quotation_id INTEGER NOT NULL REFERENCES quotations(id) ON DELETE RESTRICT,
            supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE RESTRICT,
            purchase_order_id INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE RESTRICT,
            award_reason TEXT NOT NULL CHECK(length(trim(award_reason)) BETWEEN 10 AND 2000),
            actor_user_id INTEGER NOT NULL CHECK(actor_user_id >= 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, rfq_id),
            UNIQUE(company_id, purchase_order_id)
        );
        CREATE INDEX IF NOT EXISTS ix_rfq_award_decisions_company_time
            ON rfq_award_decisions(company_id, created_at DESC, id DESC);
        CREATE TRIGGER IF NOT EXISTS guard_rfq_award_decision_insert
        BEFORE INSERT ON rfq_award_decisions
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1
                FROM rfqs r
                JOIN quotations q ON q.rfq_id=r.id
                JOIN purchase_orders p ON p.rfq_id=r.id
                WHERE r.id=NEW.rfq_id AND r.company_id=NEW.company_id
                  AND q.id=NEW.quotation_id AND q.supplier_id=NEW.supplier_id
                  AND p.id=NEW.purchase_order_id AND p.company_id=NEW.company_id
                  AND p.quotation_id=NEW.quotation_id AND p.supplier_id=NEW.supplier_id
                  AND r.status='awarded' AND p.status='draft'
            ) THEN RAISE(ABORT, 'RFQ award decision must match the awarded quotation and draft purchase order') END;
        END;
        CREATE TRIGGER IF NOT EXISTS prevent_rfq_award_decision_update
        BEFORE UPDATE ON rfq_award_decisions
        BEGIN
            SELECT RAISE(ABORT, 'RFQ award decisions are append-only');
        END;
        CREATE TRIGGER IF NOT EXISTS prevent_rfq_award_decision_delete
        BEFORE DELETE ON rfq_award_decisions
        BEGIN
            SELECT RAISE(ABORT, 'RFQ award decisions are append-only');
        END;
        CREATE TABLE IF NOT EXISTS purchase_order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES purchase_orders(id),
            item_number TEXT NOT NULL,
            description TEXT NOT NULL,
            quantity_milli INTEGER NOT NULL CHECK(quantity_milli > 0),
            unit TEXT NOT NULL,
            unit_price_minor INTEGER NOT NULL CHECK(unit_price_minor >= 0),
            line_total_minor INTEGER NOT NULL CHECK(line_total_minor >= 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(order_id, item_number),
            UNIQUE(order_id, id)
        );
        CREATE INDEX IF NOT EXISTS ix_purchase_order_items_order
            ON purchase_order_items(order_id, id);
        CREATE TRIGGER IF NOT EXISTS prevent_purchase_order_item_after_issue
        BEFORE INSERT ON purchase_order_items
        WHEN (SELECT status FROM purchase_orders WHERE id=NEW.order_id) != 'draft'
        BEGIN
            SELECT RAISE(ABORT, 'purchase order items can only be added while order is draft');
        END;
        CREATE TABLE IF NOT EXISTS purchase_order_receipts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES purchase_orders(id),
            receipt_number TEXT NOT NULL,
            amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
            notes TEXT NOT NULL DEFAULT '',
            received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(order_id, receipt_number),
            UNIQUE(order_id, id)
        );
        CREATE TABLE IF NOT EXISTS purchase_order_returns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER REFERENCES purchase_orders(id),
            receipt_id INTEGER NOT NULL REFERENCES purchase_order_receipts(id),
            return_number TEXT NOT NULL,
            amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
            reason TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(receipt_id, return_number),
            UNIQUE(order_id, id)
        );
        """)
        # Product master data and company-scoped unit conversions are additive.
        db.executescript("""
        CREATE TABLE IF NOT EXISTS stock_units (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            dimension TEXT NOT NULL CHECK(dimension IN ('count','mass','volume','length','area','time','other')),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id,code),
            UNIQUE(company_id,id)
        );
        CREATE INDEX IF NOT EXISTS ix_stock_units_company_active
            ON stock_units(company_id,is_active,code);
        CREATE TABLE IF NOT EXISTS stock_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            sku TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '',
            base_unit_id INTEGER NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id,sku),
            UNIQUE(company_id,id),
            FOREIGN KEY(company_id,base_unit_id) REFERENCES stock_units(company_id,id)
        );
        CREATE INDEX IF NOT EXISTS ix_stock_items_company_active
            ON stock_items(company_id,is_active,name);
        CREATE TABLE IF NOT EXISTS stock_item_units (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            stock_item_id INTEGER NOT NULL,
            unit_id INTEGER NOT NULL,
            to_base_numerator INTEGER NOT NULL CHECK(to_base_numerator > 0),
            to_base_denominator INTEGER NOT NULL CHECK(to_base_denominator > 0),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id,stock_item_id,unit_id),
            UNIQUE(company_id,id,stock_item_id),
            FOREIGN KEY(company_id,stock_item_id) REFERENCES stock_items(company_id,id),
            FOREIGN KEY(company_id,unit_id) REFERENCES stock_units(company_id,id)
        );
        CREATE INDEX IF NOT EXISTS ix_stock_item_units_item
            ON stock_item_units(company_id,stock_item_id,is_active);
        CREATE TRIGGER IF NOT EXISTS validate_stock_item_unit_dimension
        BEFORE INSERT ON stock_item_units
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM stock_items i
                JOIN stock_units base_u ON base_u.id=i.base_unit_id AND base_u.company_id=i.company_id
                JOIN stock_units selected_u ON selected_u.id=NEW.unit_id AND selected_u.company_id=NEW.company_id
                WHERE i.id=NEW.stock_item_id AND i.company_id=NEW.company_id
                  AND base_u.dimension=selected_u.dimension
            ) THEN RAISE(ABORT,'stock item unit dimension/company mismatch') END;
        END;
        """)
        item_columns = {row["name"] for row in db.execute("PRAGMA table_info(purchase_order_items)")}
        if "company_id" not in item_columns:
            db.execute("ALTER TABLE purchase_order_items ADD COLUMN company_id TEXT NOT NULL DEFAULT ''")
        if "stock_item_id" not in item_columns:
            db.execute("ALTER TABLE purchase_order_items ADD COLUMN stock_item_id INTEGER")
        if "stock_item_unit_id" not in item_columns:
            db.execute("ALTER TABLE purchase_order_items ADD COLUMN stock_item_unit_id INTEGER")
        db.execute(
            """UPDATE purchase_order_items SET company_id=(
                   SELECT company_id FROM purchase_orders WHERE purchase_orders.id=purchase_order_items.order_id
               ) WHERE company_id='' OR company_id IS NULL"""
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS ix_purchase_order_items_company_stock_item "
            "ON purchase_order_items(company_id,stock_item_id,order_id)"
        )
        db.executescript("""
        CREATE TRIGGER IF NOT EXISTS validate_purchase_order_stock_reference_insert
        BEFORE INSERT ON purchase_order_items
        BEGIN
            SELECT CASE WHEN NEW.company_id != (
                SELECT company_id FROM purchase_orders WHERE id=NEW.order_id
            ) THEN RAISE(ABORT,'purchase order item company mismatch') END;
            SELECT CASE WHEN (NEW.stock_item_id IS NULL) != (NEW.stock_item_unit_id IS NULL)
                THEN RAISE(ABORT,'stock item and stock item unit must be supplied together') END;
            SELECT CASE WHEN NEW.stock_item_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM stock_items i
                JOIN stock_item_units iu ON iu.company_id=i.company_id AND iu.stock_item_id=i.id
                JOIN stock_units u ON u.company_id=iu.company_id AND u.id=iu.unit_id
                WHERE i.id=NEW.stock_item_id AND i.company_id=NEW.company_id AND i.is_active=1
                  AND iu.id=NEW.stock_item_unit_id AND iu.is_active=1 AND u.is_active=1
                  AND u.code=NEW.unit
            ) THEN RAISE(ABORT,'stock item or unit is inactive or outside company') END;
        END;
        CREATE TRIGGER IF NOT EXISTS validate_purchase_order_stock_reference_update
        BEFORE UPDATE OF company_id,order_id,stock_item_id,stock_item_unit_id,unit ON purchase_order_items
        BEGIN
            SELECT CASE WHEN NEW.company_id != (
                SELECT company_id FROM purchase_orders WHERE id=NEW.order_id
            ) THEN RAISE(ABORT,'purchase order item company mismatch') END;
            SELECT CASE WHEN (NEW.stock_item_id IS NULL) != (NEW.stock_item_unit_id IS NULL)
                THEN RAISE(ABORT,'stock item and stock item unit must be supplied together') END;
            SELECT CASE WHEN NEW.stock_item_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM stock_items i
                JOIN stock_item_units iu ON iu.company_id=i.company_id AND iu.stock_item_id=i.id
                JOIN stock_units u ON u.company_id=iu.company_id AND u.id=iu.unit_id
                WHERE i.id=NEW.stock_item_id AND i.company_id=NEW.company_id AND i.is_active=1
                  AND iu.id=NEW.stock_item_unit_id AND iu.is_active=1 AND u.is_active=1
                  AND u.code=NEW.unit
            ) THEN RAISE(ABORT,'stock item or unit is inactive or outside company') END;
        END;
        """)

        # Forward-compatible SQLite schema adjustments for existing local databases.
        rfq_columns = {row["name"] for row in db.execute("PRAGMA table_info(rfqs)")}
        if "contract_id" not in rfq_columns:
            db.execute(
                "ALTER TABLE rfqs ADD COLUMN contract_id INTEGER REFERENCES contracts(id) ON DELETE RESTRICT"
            )
        if "response_due_date" not in rfq_columns:
            db.execute("ALTER TABLE rfqs ADD COLUMN response_due_date TEXT")
        db.executescript("""
        CREATE INDEX IF NOT EXISTS ix_rfqs_company_contract
            ON rfqs(company_id,contract_id) WHERE contract_id IS NOT NULL;
        CREATE TRIGGER IF NOT EXISTS validate_rfq_contract_company_insert
        BEFORE INSERT ON rfqs
        WHEN NEW.contract_id IS NOT NULL
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM contracts c
                WHERE c.id=NEW.contract_id AND c.company_id=NEW.company_id
            ) THEN RAISE(ABORT,'RFQ contract/company association is invalid') END;
        END;
        CREATE TRIGGER IF NOT EXISTS validate_rfq_contract_company_update
        BEFORE UPDATE OF company_id,contract_id ON rfqs
        WHEN NEW.contract_id IS NOT NULL
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM contracts c
                WHERE c.id=NEW.contract_id AND c.company_id=NEW.company_id
            ) THEN RAISE(ABORT,'RFQ contract/company association is invalid') END;
        END;
        """)
        receipt_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(purchase_order_receipts)")
        }
        if "warehouse_id" not in receipt_columns:
            db.execute(
                "ALTER TABLE purchase_order_receipts ADD COLUMN warehouse_id INTEGER REFERENCES warehouses(id)"
            )
        db.execute(
            """CREATE TRIGGER IF NOT EXISTS validate_receipt_warehouse
               BEFORE INSERT ON purchase_order_receipts
               BEGIN
                   SELECT CASE WHEN NEW.warehouse_id IS NULL
                       THEN RAISE(ABORT, 'receipt requires warehouse') END;
                   SELECT CASE WHEN NOT EXISTS (
                       SELECT 1 FROM purchase_orders p JOIN warehouses w ON w.company_id=p.company_id
                       WHERE p.id=NEW.order_id AND w.id=NEW.warehouse_id AND w.is_active=1
                   ) THEN RAISE(ABORT, 'receipt warehouse/company mismatch or inactive') END;
               END"""
        )
        return_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(purchase_order_returns)")
        }
        if "order_id" not in return_columns:
            db.execute("ALTER TABLE purchase_order_returns ADD COLUMN order_id INTEGER")
        db.execute(
            """UPDATE purchase_order_returns
               SET order_id = (
                   SELECT order_id FROM purchase_order_receipts
                   WHERE purchase_order_receipts.id = purchase_order_returns.receipt_id
               )
               WHERE order_id IS NULL"""
        )
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_receipt_order_id ON purchase_order_receipts(order_id,id)"
        )
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_item_order_id ON purchase_order_items(order_id,id)"
        )
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_return_order_id ON purchase_order_returns(order_id,id)"
        )
        db.executescript("""
        CREATE TABLE IF NOT EXISTS purchase_order_receipt_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            receipt_id INTEGER NOT NULL,
            order_item_id INTEGER NOT NULL,
            quantity_milli INTEGER NOT NULL CHECK(quantity_milli > 0),
            amount_minor INTEGER NOT NULL CHECK(amount_minor >= 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(order_id,receipt_id)
                REFERENCES purchase_order_receipts(order_id,id),
            FOREIGN KEY(order_id,order_item_id)
                REFERENCES purchase_order_items(order_id,id),
            UNIQUE(receipt_id,order_item_id)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS ux_receipt_item_order_id
            ON purchase_order_receipt_items(order_id,id);
        CREATE INDEX IF NOT EXISTS ix_receipt_items_order_item
            ON purchase_order_receipt_items(order_item_id,receipt_id);
        CREATE TABLE IF NOT EXISTS purchase_order_return_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            return_id INTEGER NOT NULL,
            receipt_item_id INTEGER NOT NULL,
            quantity_milli INTEGER NOT NULL CHECK(quantity_milli > 0),
            amount_minor INTEGER NOT NULL CHECK(amount_minor >= 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(order_id,return_id)
                REFERENCES purchase_order_returns(order_id,id),
            FOREIGN KEY(order_id,receipt_item_id)
                REFERENCES purchase_order_receipt_items(order_id,id),
            UNIQUE(return_id,receipt_item_id)
        );
        CREATE INDEX IF NOT EXISTS ix_return_items_receipt_item
            ON purchase_order_return_items(receipt_item_id,return_id);

        CREATE TRIGGER IF NOT EXISTS validate_receipt_item_allocation
        BEFORE INSERT ON purchase_order_receipt_items
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM purchase_order_receipts r
                JOIN purchase_order_items i
                  ON i.order_id=r.order_id AND i.id=NEW.order_item_id
                WHERE r.id=NEW.receipt_id AND r.order_id=NEW.order_id
            ) THEN RAISE(ABORT, 'receipt item/order mismatch') END;
            SELECT CASE WHEN
                COALESCE((SELECT SUM(quantity_milli) FROM purchase_order_receipt_items
                          WHERE order_item_id=NEW.order_item_id),0) + NEW.quantity_milli >
                (SELECT quantity_milli FROM purchase_order_items
                 WHERE id=NEW.order_item_id AND order_id=NEW.order_id)
            THEN RAISE(ABORT, 'received quantity exceeds ordered quantity') END;
            SELECT CASE WHEN NEW.amount_minor != (
                (NEW.quantity_milli * (SELECT unit_price_minor FROM purchase_order_items
                 WHERE id=NEW.order_item_id AND order_id=NEW.order_id) + 500) / 1000
            ) THEN RAISE(ABORT, 'receipt item amount mismatch') END;
        END;

        CREATE TRIGGER IF NOT EXISTS validate_return_item_allocation
        BEFORE INSERT ON purchase_order_return_items
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1
                FROM purchase_order_returns r
                JOIN purchase_order_receipt_items ri
                  ON ri.id=NEW.receipt_item_id AND ri.order_id=NEW.order_id
                WHERE r.id=NEW.return_id AND r.order_id=NEW.order_id
                  AND r.receipt_id=ri.receipt_id
            ) THEN RAISE(ABORT, 'return item/receipt mismatch') END;
            SELECT CASE WHEN
                COALESCE((SELECT SUM(quantity_milli) FROM purchase_order_return_items
                          WHERE receipt_item_id=NEW.receipt_item_id),0) + NEW.quantity_milli >
                (SELECT quantity_milli FROM purchase_order_receipt_items
                 WHERE id=NEW.receipt_item_id AND order_id=NEW.order_id)
            THEN RAISE(ABORT, 'returned quantity exceeds received quantity') END;
            SELECT CASE WHEN NEW.amount_minor != (
                (NEW.quantity_milli * (
                    SELECT oi.unit_price_minor
                    FROM purchase_order_receipt_items ri
                    JOIN purchase_order_items oi
                      ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
                    WHERE ri.id=NEW.receipt_item_id AND ri.order_id=NEW.order_id
                ) + 500) / 1000
            ) THEN RAISE(ABORT, 'return item amount mismatch') END;
        END;
        """)
        # Additive receiving-quality fields. Existing receipts are preserved as
        # accepted stock; newly recorded receipt lines are explicitly pending.
        receipt_item_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(purchase_order_receipt_items)")
        }
        if "quality_status" not in receipt_item_columns:
            db.execute(
                "ALTER TABLE purchase_order_receipt_items ADD COLUMN quality_status TEXT NOT NULL DEFAULT 'accepted' "
                "CHECK(quality_status IN ('pending','accepted','quarantined','rejected'))"
            )
        if "quality_note" not in receipt_item_columns:
            db.execute(
                "ALTER TABLE purchase_order_receipt_items ADD COLUMN quality_note TEXT NOT NULL DEFAULT ''"
            )
        if "quality_inspected_by" not in receipt_item_columns:
            db.execute(
                "ALTER TABLE purchase_order_receipt_items ADD COLUMN quality_inspected_by TEXT"
            )
        if "quality_inspected_at" not in receipt_item_columns:
            db.execute(
                "ALTER TABLE purchase_order_receipt_items ADD COLUMN quality_inspected_at TEXT"
            )
        db.execute(
            "CREATE INDEX IF NOT EXISTS ix_receipt_items_quality_status "
            "ON purchase_order_receipt_items(order_id,quality_status,receipt_id)"
        )
        db.executescript("""
        CREATE TRIGGER IF NOT EXISTS validate_receipt_item_quality_update
        BEFORE UPDATE OF quality_status,quality_note,quality_inspected_by,quality_inspected_at
        ON purchase_order_receipt_items
        WHEN NEW.quality_status != OLD.quality_status
        BEGIN
            SELECT CASE WHEN OLD.quality_status='rejected'
                THEN RAISE(ABORT,'rejected receipt item quality status is terminal') END;
            SELECT CASE WHEN NEW.quality_status NOT IN ('accepted','quarantined','rejected')
                THEN RAISE(ABORT,'invalid receipt item quality transition') END;
            SELECT CASE WHEN NEW.quality_status IN ('quarantined','rejected') AND length(trim(NEW.quality_note))=0
                THEN RAISE(ABORT,'quality note is required for quarantine or rejection') END;
            SELECT CASE WHEN NEW.quality_inspected_by IS NULL OR NEW.quality_inspected_at IS NULL
                THEN RAISE(ABORT,'quality inspection identity and timestamp are required') END;
        END;
        CREATE TRIGGER IF NOT EXISTS validate_return_item_quality_disposition
        BEFORE INSERT ON purchase_order_return_items
        WHEN COALESCE((
            SELECT quality_status FROM purchase_order_receipt_items
            WHERE id=NEW.receipt_item_id AND order_id=NEW.order_id
        ),'') NOT IN ('accepted','rejected')
        BEGIN
            SELECT RAISE(ABORT,'supplier return requires an accepted or rejected quality disposition');
        END;
        """)
        # Internal warehouse transfers are immutable, company-scoped stock movements.
        db.executescript("""
        CREATE UNIQUE INDEX IF NOT EXISTS ux_warehouses_company_id
            ON warehouses(company_id,id);
        CREATE TABLE IF NOT EXISTS stock_transfers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            transfer_number TEXT NOT NULL,
            source_warehouse_id INTEGER NOT NULL,
            destination_warehouse_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'posted' CHECK(status='posted'),
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id,transfer_number),
            UNIQUE(company_id,id),
            CHECK(source_warehouse_id <> destination_warehouse_id),
            FOREIGN KEY(company_id,source_warehouse_id) REFERENCES warehouses(company_id,id),
            FOREIGN KEY(company_id,destination_warehouse_id) REFERENCES warehouses(company_id,id)
        );
        CREATE INDEX IF NOT EXISTS ix_stock_transfers_company_created
            ON stock_transfers(company_id,created_at,id);
        CREATE TABLE IF NOT EXISTS stock_transfer_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            transfer_id INTEGER NOT NULL,
            stock_item_id INTEGER NOT NULL,
            sku_snapshot TEXT NOT NULL,
            name_snapshot TEXT NOT NULL,
            unit_snapshot TEXT NOT NULL,
            quantity_milli INTEGER NOT NULL CHECK(quantity_milli > 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id,transfer_id,stock_item_id),
            FOREIGN KEY(company_id,transfer_id) REFERENCES stock_transfers(company_id,id),
            FOREIGN KEY(company_id,stock_item_id) REFERENCES stock_items(company_id,id)
        );
        CREATE INDEX IF NOT EXISTS ix_stock_transfer_items_item
            ON stock_transfer_items(company_id,stock_item_id,transfer_id);

        CREATE TRIGGER IF NOT EXISTS validate_stock_transfer_header_insert
        BEFORE INSERT ON stock_transfers
        BEGIN
            SELECT CASE WHEN NEW.source_warehouse_id=NEW.destination_warehouse_id
                THEN RAISE(ABORT,'source and destination warehouse must differ') END;
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM warehouses a JOIN warehouses b
                  ON b.id=NEW.destination_warehouse_id AND b.company_id=NEW.company_id
                WHERE a.id=NEW.source_warehouse_id AND a.company_id=NEW.company_id
                  AND a.is_active=1 AND b.is_active=1
            ) THEN RAISE(ABORT,'transfer warehouses must be active and belong to company') END;
        END;
        CREATE TRIGGER IF NOT EXISTS prevent_stock_transfer_header_update
        BEFORE UPDATE ON stock_transfers
        BEGIN
            SELECT RAISE(ABORT,'posted stock transfers are immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS prevent_stock_transfer_header_delete
        BEFORE DELETE ON stock_transfers
        BEGIN
            SELECT RAISE(ABORT,'posted stock transfers are immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS validate_stock_transfer_item_insert
        BEFORE INSERT ON stock_transfer_items
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM stock_transfers t JOIN stock_items i
                  ON i.company_id=t.company_id AND i.id=NEW.stock_item_id AND i.is_active=1
                WHERE t.id=NEW.transfer_id AND t.company_id=NEW.company_id
                  AND t.status='posted'
            ) THEN RAISE(ABORT,'transfer item/company/catalog mismatch') END;
            SELECT CASE WHEN NEW.quantity_milli > (
                COALESCE((
                    SELECT SUM(CASE WHEN ri.quality_status='accepted' THEN
                        (CASE WHEN iu.id IS NULL THEN ri.quantity_milli
                              ELSE CAST(ROUND(1.0*ri.quantity_milli*iu.to_base_numerator/iu.to_base_denominator) AS INTEGER) END)
                        -(CASE WHEN iu.id IS NULL THEN COALESCE(ret.returned_quantity_milli,0)
                               ELSE CAST(ROUND(1.0*COALESCE(ret.returned_quantity_milli,0)*iu.to_base_numerator/iu.to_base_denominator) AS INTEGER) END)
                        ELSE 0 END)
                    FROM purchase_order_receipt_items ri
                    JOIN purchase_order_receipts r ON r.id=ri.receipt_id AND r.order_id=ri.order_id
                    JOIN purchase_order_items oi ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
                    LEFT JOIN stock_item_units iu ON iu.id=oi.stock_item_unit_id
                         AND iu.company_id=oi.company_id AND iu.stock_item_id=oi.stock_item_id
                    LEFT JOIN (
                        SELECT receipt_item_id,SUM(quantity_milli) AS returned_quantity_milli
                        FROM purchase_order_return_items GROUP BY receipt_item_id
                    ) ret ON ret.receipt_item_id=ri.id
                    WHERE r.warehouse_id=(SELECT source_warehouse_id FROM stock_transfers WHERE id=NEW.transfer_id)
                      AND oi.stock_item_id=NEW.stock_item_id
                ),0)
                + COALESCE((
                    SELECT SUM(CASE WHEN t.destination_warehouse_id=x.source_warehouse_id THEN ti.quantity_milli
                                    ELSE -ti.quantity_milli END)
                    FROM stock_transfer_items ti JOIN stock_transfers t
                      ON t.id=ti.transfer_id AND t.company_id=ti.company_id
                    JOIN (SELECT source_warehouse_id FROM stock_transfers WHERE id=NEW.transfer_id) x
                      ON t.source_warehouse_id=x.source_warehouse_id OR t.destination_warehouse_id=x.source_warehouse_id
                    WHERE ti.company_id=NEW.company_id AND ti.stock_item_id=NEW.stock_item_id
                      AND t.status='posted'
                ),0)
            ) THEN RAISE(ABORT,'insufficient available stock for warehouse transfer') END;
        END;
        CREATE TRIGGER IF NOT EXISTS prevent_stock_transfer_item_update
        BEFORE UPDATE ON stock_transfer_items
        BEGIN
            SELECT RAISE(ABORT,'posted stock transfer items are immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS prevent_stock_transfer_item_delete
        BEFORE DELETE ON stock_transfer_items
        BEGIN
            SELECT RAISE(ABORT,'posted stock transfer items are immutable');
        END;

        CREATE TRIGGER IF NOT EXISTS prevent_quality_reclassification_after_transfer
        BEFORE UPDATE OF quality_status ON purchase_order_receipt_items
        WHEN OLD.quality_status='accepted' AND NEW.quality_status IN ('quarantined','rejected')
        AND EXISTS (
            SELECT 1 FROM purchase_order_receipts r
            JOIN purchase_order_items oi ON oi.order_id=r.order_id
            JOIN stock_transfers t ON t.source_warehouse_id=r.warehouse_id
               AND t.company_id=(SELECT company_id FROM stock_items WHERE id=oi.stock_item_id)
               AND t.status='posted'
            JOIN stock_transfer_items ti ON ti.transfer_id=t.id AND ti.company_id=t.company_id
               AND ti.stock_item_id=oi.stock_item_id
            WHERE r.id=OLD.receipt_id AND r.order_id=OLD.order_id
              AND oi.id=OLD.order_item_id AND oi.stock_item_id IS NOT NULL
        )
        BEGIN
            SELECT RAISE(ABORT,'accepted stock cannot be reclassified after transfer without lot traceability');
        END;

        CREATE TRIGGER IF NOT EXISTS validate_return_item_available_stock
        BEFORE INSERT ON purchase_order_return_items
        WHEN EXISTS (
            SELECT 1
            FROM purchase_order_receipt_items ri
            JOIN purchase_order_receipts r ON r.id=ri.receipt_id AND r.order_id=ri.order_id
            JOIN purchase_order_items oi ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
            LEFT JOIN stock_item_units iu ON iu.id=oi.stock_item_unit_id
                 AND iu.company_id=oi.company_id AND iu.stock_item_id=oi.stock_item_id
            WHERE ri.id=NEW.receipt_item_id AND ri.order_id=NEW.order_id
              AND ri.quality_status='accepted' AND oi.stock_item_id IS NOT NULL
              AND CAST(ROUND(1.0*NEW.quantity_milli*COALESCE(iu.to_base_numerator,1)
                             /COALESCE(iu.to_base_denominator,1)) AS INTEGER) > (
                COALESCE((
                    SELECT SUM(CASE WHEN accepted.quality_status='accepted' THEN
                        (CASE WHEN unit_link.id IS NULL THEN accepted.quantity_milli
                              ELSE CAST(ROUND(1.0*accepted.quantity_milli*unit_link.to_base_numerator/unit_link.to_base_denominator) AS INTEGER) END)
                        -(CASE WHEN unit_link.id IS NULL THEN COALESCE(ret.returned_quantity_milli,0)
                               ELSE CAST(ROUND(1.0*COALESCE(ret.returned_quantity_milli,0)*unit_link.to_base_numerator/unit_link.to_base_denominator) AS INTEGER) END)
                        ELSE 0 END)
                    FROM purchase_order_receipt_items accepted
                    JOIN purchase_order_receipts accepted_receipt
                      ON accepted_receipt.id=accepted.receipt_id AND accepted_receipt.order_id=accepted.order_id
                    JOIN purchase_order_items accepted_order_item
                      ON accepted_order_item.id=accepted.order_item_id AND accepted_order_item.order_id=accepted.order_id
                    LEFT JOIN stock_item_units unit_link ON unit_link.id=accepted_order_item.stock_item_unit_id
                         AND unit_link.company_id=accepted_order_item.company_id
                         AND unit_link.stock_item_id=accepted_order_item.stock_item_id
                    LEFT JOIN (
                        SELECT receipt_item_id,SUM(quantity_milli) AS returned_quantity_milli
                        FROM purchase_order_return_items GROUP BY receipt_item_id
                    ) ret ON ret.receipt_item_id=accepted.id
                    WHERE accepted_receipt.warehouse_id=r.warehouse_id
                      AND accepted_order_item.stock_item_id=oi.stock_item_id
                ),0)
                + COALESCE((
                    SELECT SUM(CASE WHEN t.destination_warehouse_id=r.warehouse_id
                                    THEN ti.quantity_milli ELSE -ti.quantity_milli END)
                    FROM stock_transfer_items ti JOIN stock_transfers t
                      ON t.id=ti.transfer_id AND t.company_id=ti.company_id
                    WHERE t.company_id=oi.company_id AND t.status='posted'
                      AND ti.stock_item_id=oi.stock_item_id
                      AND (t.source_warehouse_id=r.warehouse_id OR t.destination_warehouse_id=r.warehouse_id)
                ),0)
              )
        )
        BEGIN
            SELECT RAISE(ABORT,'supplier return exceeds accepted stock remaining in receipt warehouse');
        END;
        """)


class SupplierCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    supplier_code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=240)
    national_id: str = Field(default="", max_length=80)
    contact_name: str = Field(default="", max_length=160)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)

    @field_validator(
        "company_id", "supplier_code", "name", "national_id",
        "contact_name", "email", "phone", mode="before"
    )
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class SupplierUpdate(BaseModel):
    """Allowlisted supplier profile changes; company and supplier code stay immutable."""
    model_config = {"extra": "forbid"}

    company_id: str = Field(min_length=1, max_length=80)
    name: str | None = Field(default=None, min_length=1, max_length=240)
    national_id: str | None = Field(default=None, max_length=80)
    contact_name: str | None = Field(default=None, max_length=160)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    status: Literal["active", "inactive"] | None = None


class SupplierUpdateIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    supplier_id: int = Field(gt=0)
    changes: dict[str, Any]


class RfqStateIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    rfq_id: int = Field(gt=0)
    target: Literal["closed", "cancelled"]


class RfqCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    rfq_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=10000)
    contract_id: int | None = Field(default=None, gt=0)
    response_due_date: date | None = None
    supplier_ids: list[int] = Field(min_length=1)

    @field_validator("company_id", "rfq_number", "title", "description", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("supplier_ids")
    @classmethod
    def validate_supplier_ids(cls, values: list[int]) -> list[int]:
        if any(supplier_id <= 0 for supplier_id in values):
            raise ValueError("شناسه تأمین‌کننده باید عددی مثبت باشد")
        if len(values) != len(set(values)):
            raise ValueError("هر تأمین‌کننده فقط یک بار می‌تواند به استعلام اضافه شود")
        return values


class QuotationCreate(BaseModel):
    supplier_id: int
    amount_minor: int = Field(ge=0)
    currency: str = Field(default="IRR", min_length=3, max_length=3)
    delivery_days: int = Field(ge=0)
    notes: str = Field(default="", max_length=4000)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip().upper()
            if len(value) != 3 or not value.isascii() or not value.isalpha():
                raise ValueError("کد ارز باید دقیقاً سه حرف لاتین باشد")
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def normalize_notes(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class QuotationSubmissionFingerprint(BaseModel):
    rfq_id: int = Field(gt=0)
    quotation: QuotationCreate


class PurchaseOrderCreate(BaseModel):
    model_config = {"extra": "forbid"}

    company_id: str = Field(min_length=1, max_length=80)
    po_number: str = Field(min_length=1, max_length=100)
    quotation_id: int = Field(gt=0)
    award_reason: str = Field(min_length=10, max_length=2000)

    @field_validator("company_id", "po_number", "award_reason", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("award_reason")
    @classmethod
    def validate_award_reason(cls, value: str) -> str:
        if len(value) < 10:
            raise ValueError("برای تعیین برنده، شرح دلیل انتخاب حداقل ۱۰ نویسه غیرخالی باشد")
        return value

class PurchaseOrderIssueFingerprint(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    order_id: int = Field(gt=0)



class PurchaseOrderItemCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    item_number: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    quantity_milli: int = Field(gt=0)
    unit: str = Field(default="", max_length=40)
    unit_price_minor: int = Field(ge=0)
    stock_item_id: int | None = Field(default=None, gt=0)
    stock_item_unit_id: int | None = Field(default=None, gt=0)


def _line_total_minor(quantity_milli: int, unit_price_minor: int) -> int:
    # Quantity is stored as thousandths; round minor currency units half-up.
    return (quantity_milli * unit_price_minor + 500) // 1000


def _unique_error(exc: Exception, message: str):
    detail = str(exc).lower()
    if ("unique constraint failed" in detail
            or "duplicate key value violates unique constraint" in detail
            or getattr(exc, "sqlstate", None) == "23505"):
        raise HTTPException(409, message) from exc
    raise exc


def _rfq_deadline_date(value):
    if value is None or value == "":
        return None
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def _decorate_rfq(row):
    result = dict(row)
    deadline = _rfq_deadline_date(result.get("response_due_date"))
    if deadline is None:
        result["deadline_state"] = "not_set"
    elif deadline < date.today():
        result["deadline_state"] = "expired"
    elif deadline == date.today():
        result["deadline_state"] = "due_today"
    else:
        result["deadline_state"] = "upcoming"
    result["accepts_quotations"] = (
        result.get("status") == "open" and result["deadline_state"] != "expired"
    )
    return result


@router.post("/suppliers", status_code=201)
def create_supplier(
    payload: SupplierCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Create a supplier once when a client retries after an uncertain response."""
    try:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            authorize_company(db, actor, payload.company_id, "specialist")
            operation = "commercial.supplier.create"
            replay = _claim_idempotency(
                db,
                company_id=payload.company_id,
                actor=actor,
                operation=operation,
                key=idempotency_key,
                payload=payload,
            )
            if replay is not None:
                return JSONResponse(
                    status_code=replay.status_code,
                    content=replay.body,
                    headers={"Idempotency-Replayed": "true"},
                )
            cur = db.execute(
                """INSERT INTO suppliers(company_id,supplier_code,name,national_id,contact_name,email,phone)
                   VALUES(?,?,?,?,?,?,?)""",
                (payload.company_id,payload.supplier_code,payload.name,payload.national_id,
                 payload.contact_name,payload.email,payload.phone),
            )
            write_audit(db, company_id=payload.company_id, actor=actor,
                        entity_type="supplier", entity_id=cur.lastrowid,
                        action="supplier.created",
                        details={"supplier_code": payload.supplier_code, "name": payload.name})
            result = dict(
                db.execute("SELECT * FROM suppliers WHERE id=?", (cur.lastrowid,)).fetchone()
            )
            _complete_idempotency(
                db,
                company_id=payload.company_id,
                actor=actor,
                operation=operation,
                key=idempotency_key,
                status_code=201,
                body=result,
            )
            return result
    except Exception as exc:
        _unique_error(exc, "کد تأمین‌کننده در این شرکت تکراری است")


@router.patch("/suppliers/{supplier_id}")
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Update a supplier profile or its active status within one company."""
    changes = payload.model_dump(exclude={"company_id"}, exclude_unset=True)
    if not changes:
        raise HTTPException(422, "حداقل یک فیلد برای ویرایش انتخاب کنید")
    for field, value in changes.items():
        if value is None:
            raise HTTPException(422, "مقدار خالی مجاز نیست؛ برای پاک‌کردن متن، رشته خالی ارسال کنید")
        if isinstance(value, str):
            normalized = value.strip()
            if field == "name" and not normalized:
                raise HTTPException(422, "نام تأمین‌کننده نمی‌تواند خالی باشد")
            if field == "email":
                normalized = normalized.lower()
            changes[field] = normalized

    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        operation = "commercial.supplier.update"
        fingerprint = SupplierUpdateIdempotency(
            company_id=payload.company_id,
            supplier_id=supplier_id,
            changes=dict(changes),
        )
        replay = _claim_idempotency(
            db, company_id=payload.company_id, actor=actor,
            operation=operation, key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        supplier = db.execute(
            "SELECT * FROM suppliers WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (supplier_id, payload.company_id),
        ).fetchone()
        if supplier is None:
            raise HTTPException(404, "تأمین‌کننده در شرکت انتخاب‌شده یافت نشد")
        effective = {
            field: value for field, value in changes.items()
            if str(supplier[field]) != value
        }
        if not effective:
            result = dict(supplier)
            _complete_idempotency(
                db, company_id=payload.company_id, actor=actor,
                operation=operation, key=idempotency_key,
                status_code=200, body=result,
            )
            return result
        assignments = ", ".join(f"{field}=?" for field in effective)
        db.execute(
            f"UPDATE suppliers SET {assignments} WHERE id=? AND company_id=?",
            [*effective.values(), supplier_id, payload.company_id],
        )
        status_changed = "status" in effective
        write_audit(
            db,
            company_id=payload.company_id,
            actor=actor,
            entity_type="supplier",
            entity_id=supplier_id,
            action="supplier.status_changed" if status_changed and len(effective) == 1 else "supplier.updated",
            details={
                "changed_fields": sorted(effective),
                "status": effective.get("status", supplier["status"]),
            },
        )
        updated = db.execute(
            "SELECT * FROM suppliers WHERE id=? AND company_id=?",
            (supplier_id, payload.company_id),
        ).fetchone()
        result = dict(updated)
        _complete_idempotency(
            db, company_id=payload.company_id, actor=actor,
            operation=operation, key=idempotency_key,
            status_code=200, body=result,
        )
        return result


@router.get("/suppliers")
def list_suppliers(
    response: Response,
    company_id: str,
    limit: int = Query(default=250, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        total = db.execute(
            "SELECT COUNT(*) AS total FROM suppliers WHERE company_id=?", (company_id,)
        ).fetchone()["total"]
        rows = db.execute(
            "SELECT * FROM suppliers WHERE company_id=? ORDER BY name,id LIMIT ? OFFSET ?",
            (company_id, limit, offset),
        ).fetchall()
        _set_catalog_page_headers(response, total, limit, offset, len(rows))
        return [dict(row) for row in rows]


@router.post("/rfqs", status_code=201)
def create_rfq(
    payload: RfqCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    if payload.response_due_date and payload.response_due_date < date.today():
        raise HTTPException(422, "مهلت دریافت پیشنهاد نمی‌تواند در گذشته باشد")
    if len(set(payload.supplier_ids)) != len(payload.supplier_ids):
        raise HTTPException(422, "تأمین‌کننده تکراری در فهرست دعوت وجود دارد")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        operation = "commercial.rfq.create"
        # Supplier invitations are a set, so their JSON order must not change
        # the semantic request fingerprint used for idempotent replay.
        fingerprint = payload.model_copy(update={"supplier_ids": sorted(payload.supplier_ids)})
        replay = _claim_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        if payload.contract_id is not None:
            parent_contract = db.execute(
                "SELECT id FROM contracts WHERE id=? AND company_id=?",
                (payload.contract_id, payload.company_id),
            ).fetchone()
            if parent_contract is None:
                raise HTTPException(
                    422, "قرارداد مرجع باید وجود داشته و متعلق به همین شرکت باشد"
                )
        placeholders = ",".join("?" for _ in payload.supplier_ids)
        suppliers = db.execute(
            f"SELECT id FROM suppliers WHERE company_id=? AND status='active' AND id IN ({placeholders})" +
            (" FOR UPDATE" if is_postgres() else ""),
            [payload.company_id, *payload.supplier_ids],
        ).fetchall()
        if len(suppliers) != len(payload.supplier_ids):
            raise HTTPException(422, "همه تأمین‌کنندگان فعال و متعلق به شرکت نیستند")
        try:
            cur = db.execute(
                """INSERT INTO rfqs(
                       company_id,rfq_number,title,description,contract_id,response_due_date
                   ) VALUES(?,?,?,?,?,?)""",
                (payload.company_id,payload.rfq_number,payload.title,payload.description,
                 payload.contract_id,
                 payload.response_due_date.isoformat() if payload.response_due_date else None),
            )
        except Exception as exc:
            _unique_error(exc, "شماره استعلام در این شرکت تکراری است")
        rfq_id = cur.lastrowid
        db.executemany(
            "INSERT INTO rfq_invitations(rfq_id,supplier_id) VALUES(?,?)",
            [(rfq_id, supplier_id) for supplier_id in payload.supplier_ids],
        )
        write_audit(db, company_id=payload.company_id, actor=actor,
                    entity_type="rfq", entity_id=rfq_id, action="rfq.created",
                    details={"rfq_number": payload.rfq_number,
                             "contract_id": payload.contract_id,
                             "response_due_date": payload.response_due_date.isoformat()
                                 if payload.response_due_date else None,
                             "invited_supplier_count": len(payload.supplier_ids)})
        result = _decorate_rfq(
            db.execute(
                """SELECT r.*,c.contract_number,c.title AS contract_title
                   FROM rfqs r LEFT JOIN contracts c
                     ON c.id=r.contract_id AND c.company_id=r.company_id
                   WHERE r.id=?""",
                (rfq_id,),
            ).fetchone()
        )
        _complete_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            status_code=201,
            body=result,
        )
        return result


@router.post("/rfqs/{rfq_id}/quotations", status_code=201)
def submit_quotation(
    rfq_id: int,
    payload: QuotationCreate,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        rfq = db.execute(
            "SELECT * FROM rfqs WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (rfq_id, company_id),
        ).fetchone()
        if rfq is None:
            raise HTTPException(404, "استعلام یافت نشد")

        operation = "commercial.rfq.quotation.submit"
        fingerprint = QuotationSubmissionFingerprint(rfq_id=rfq_id, quotation=payload)
        replay = _claim_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )

        if rfq["status"] != "open":
            raise HTTPException(409, "ثبت پیشنهاد برای استعلام بسته مجاز نیست")
        response_due_date = _rfq_deadline_date(rfq["response_due_date"])
        if response_due_date and response_due_date < date.today():
            raise HTTPException(409, "مهلت دریافت پیشنهاد برای این استعلام پایان یافته است")
        invitation = db.execute(
            "SELECT 1 FROM rfq_invitations WHERE rfq_id=? AND supplier_id=?",
            (rfq_id, payload.supplier_id),
        ).fetchone()
        if invitation is None:
            raise HTTPException(403, "تأمین‌کننده برای این استعلام دعوت نشده است")
        supplier = db.execute(
            "SELECT status FROM suppliers WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (payload.supplier_id, company_id),
        ).fetchone()
        if supplier is None:
            raise HTTPException(404, "تأمین‌کننده یافت نشد")
        if supplier["status"] != "active":
            raise HTTPException(409, "تأمین‌کننده غیرفعال است و پیشنهاد جدید نمی‌پذیرد")
        try:
            cur = db.execute(
                """INSERT INTO quotations(rfq_id,supplier_id,amount_minor,currency,delivery_days,notes)
                   VALUES(?,?,?,?,?,?)""",
                (rfq_id,payload.supplier_id,payload.amount_minor,payload.currency,
                 payload.delivery_days,payload.notes),
            )
        except Exception as exc:
            _unique_error(exc, "این تأمین‌کننده قبلاً برای استعلام پیشنهاد ثبت کرده است")
        write_audit(db, company_id=rfq["company_id"], actor=actor,
                    entity_type="quotation", entity_id=cur.lastrowid,
                    action="quotation.submitted",
                    details={"rfq_id": rfq_id, "supplier_id": payload.supplier_id,
                             "currency": payload.currency})
        result = dict(db.execute("SELECT * FROM quotations WHERE id=?", (cur.lastrowid,)).fetchone())
        _complete_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            status_code=201,
            body=result,
        )
        return result


@router.get("/rfqs/{rfq_id}/comparison")
def compare_quotations(rfq_id: int, company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        rfq = db.execute(
            "SELECT id FROM rfqs WHERE id=? AND company_id=?", (rfq_id,company_id)
        ).fetchone()
        if rfq is None:
            raise HTTPException(404, "استعلام یافت نشد")
        rows = db.execute(
            """SELECT q.id,q.supplier_id,s.name AS supplier_name,q.amount_minor,q.currency,
                      q.delivery_days,q.notes,q.created_at
               FROM quotations q JOIN suppliers s ON s.id=q.supplier_id
               WHERE q.rfq_id=? AND q.status='submitted'
               ORDER BY q.currency,q.amount_minor,q.delivery_days""",
            (rfq_id,),
        ).fetchall()
        return {"rfq_id": rfq_id, "quotations": [dict(row) for row in rows]}


@router.get("/rfqs/{rfq_id}/invitees")
def list_rfq_invitees(
    rfq_id: int,
    company_id: str,
    actor: dict | None = Depends(current_actor_optional),
):
    """Return only the suppliers invited to this company's RFQ and their quote state."""
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        rfq = db.execute(
            "SELECT id FROM rfqs WHERE id=? AND company_id=?",
            (rfq_id, company_id),
        ).fetchone()
        if rfq is None:
            raise HTTPException(404, "استعلام یافت نشد")
        rows = db.execute(
            """SELECT s.id AS supplier_id, s.supplier_code, s.name AS supplier_name,
                      s.status AS supplier_status, q.status AS quotation_status
               FROM rfq_invitations i
               JOIN suppliers s ON s.id=i.supplier_id AND s.company_id=?
               LEFT JOIN quotations q
                 ON q.rfq_id=i.rfq_id AND q.supplier_id=i.supplier_id
               WHERE i.rfq_id=?
               ORDER BY s.name,s.id""",
            (company_id, rfq_id),
        ).fetchall()
        return [dict(row) for row in rows]


@router.get("/rfqs")
def list_rfqs(
    response: Response,
    company_id: str,
    limit: int = Query(default=250, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        total = db.execute(
            "SELECT COUNT(*) AS total FROM rfqs WHERE company_id=?", (company_id,)
        ).fetchone()["total"]
        rows = db.execute(
            """SELECT r.*,c.contract_number,c.title AS contract_title,
                      (SELECT COUNT(*) FROM rfq_invitations i WHERE i.rfq_id=r.id)
                          AS invited_supplier_count,
                      (SELECT COUNT(*) FROM quotations q WHERE q.rfq_id=r.id
                       AND q.status='submitted') AS quotation_count
               FROM rfqs r
               LEFT JOIN contracts c ON c.id=r.contract_id AND c.company_id=r.company_id
               WHERE r.company_id=?
               ORDER BY r.created_at DESC,r.id DESC LIMIT ? OFFSET ?""",
            (company_id, limit, offset),
        ).fetchall()
        _set_catalog_page_headers(response, total, limit, offset, len(rows))
        return [_decorate_rfq(row) for row in rows]


@router.post("/rfqs/{rfq_id}/close")
def close_rfq(
    rfq_id: int,
    company_id: str,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        operation = "commercial.rfq.close"
        fingerprint = RfqStateIdempotency(
            company_id=company_id, rfq_id=rfq_id, target="closed"
        )
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor,
            operation=operation, key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        rfq = db.execute(
            "SELECT * FROM rfqs WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (rfq_id, company_id),
        ).fetchone()
        if rfq is None:
            raise HTTPException(404, "استعلام یافت نشد")
        if rfq["status"] != "open":
            raise HTTPException(409, "فقط استعلام باز قابل بستن است")
        db.execute("UPDATE rfqs SET status='closed' WHERE id=?", (rfq_id,))
        write_audit(
            db, company_id=company_id, actor=actor, entity_type="rfq",
            entity_id=rfq_id, action="rfq.closed",
            details={"from": "open", "to": "closed"},
        )
        result = {"id": rfq_id, "status": "closed"}
        _complete_idempotency(
            db, company_id=company_id, actor=actor,
            operation=operation, key=idempotency_key,
            status_code=200, body=result,
        )
        return result


@router.post("/rfqs/{rfq_id}/cancel")
def cancel_rfq(
    rfq_id: int,
    company_id: str,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        operation = "commercial.rfq.cancel"
        fingerprint = RfqStateIdempotency(
            company_id=company_id, rfq_id=rfq_id, target="cancelled"
        )
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor,
            operation=operation, key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        rfq = db.execute(
            "SELECT * FROM rfqs WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (rfq_id, company_id),
        ).fetchone()
        if rfq is None:
            raise HTTPException(404, "استعلام یافت نشد")
        if rfq["status"] not in ("open", "closed"):
            raise HTTPException(409, "استعلام برنده‌شده یا لغوشده قابل لغو نیست")
        previous = rfq["status"]
        db.execute("UPDATE rfqs SET status='cancelled' WHERE id=?", (rfq_id,))
        write_audit(
            db, company_id=company_id, actor=actor, entity_type="rfq",
            entity_id=rfq_id, action="rfq.cancelled",
            details={"from": previous, "to": "cancelled"},
        )
        result = {"id": rfq_id, "status": "cancelled"}
        _complete_idempotency(
            db, company_id=company_id, actor=actor,
            operation=operation, key=idempotency_key,
            status_code=200, body=result,
        )
        return result


@router.post("/purchase-orders", status_code=201)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=16, max_length=128),
):
    """Award one RFQ quotation and create its draft purchase order atomically."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "manager")
        replay = _claim_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation="commercial.purchase-order.create",
            key=idempotency_key,
            payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        quotation = db.execute(
            """SELECT q.*,r.company_id,r.status AS rfq_status,r.contract_id,
                          c.contract_number,c.title AS contract_title,
                          s.status AS supplier_status
               FROM quotations q JOIN rfqs r ON r.id=q.rfq_id
               LEFT JOIN contracts c ON c.id=r.contract_id AND c.company_id=r.company_id
               JOIN suppliers s ON s.id=q.supplier_id AND s.company_id=r.company_id
               WHERE q.id=? AND r.company_id=?""" +
               (" FOR UPDATE OF r,s" if is_postgres() else ""),
            (payload.quotation_id, payload.company_id),
        ).fetchone()
        if quotation is None:
            raise HTTPException(404, "پیشنهاد معتبر در شرکت موردنظر یافت نشد")
        if quotation["status"] != "submitted":
            raise HTTPException(409, "فقط پیشنهاد ثبت‌شده قابل انتخاب است")
        if quotation["rfq_status"] != "open":
            raise HTTPException(409, "این استعلام باز نیست یا قبلاً تعیین برنده شده است")
        if quotation["supplier_status"] != "active":
            raise HTTPException(409, "تأمین‌کننده غیرفعال است؛ سفارش خرید جدید مجاز نیست")
        existing = db.execute(
            "SELECT id FROM purchase_orders WHERE quotation_id=?",
            (payload.quotation_id,),
        ).fetchone()
        if existing:
            raise HTTPException(409, "برای این پیشنهاد قبلاً سفارش خرید ایجاد شده است")
        try:
            cur = db.execute(
                """INSERT INTO purchase_orders(company_id,po_number,rfq_id,supplier_id,
                                                quotation_id,amount_minor,currency)
                   VALUES(?,?,?,?,?,?,?)""",
                (payload.company_id,payload.po_number,quotation["rfq_id"],quotation["supplier_id"],
                 quotation["id"],quotation["amount_minor"],quotation["currency"]),
            )
        except Exception as exc:
            _unique_error(exc, "شماره سفارش خرید یا پیشنهاد برنده قبلاً استفاده شده است")

        db.execute("UPDATE rfqs SET status='awarded' WHERE id=?", (quotation["rfq_id"],))
        award_cur = db.execute(
            """INSERT INTO rfq_award_decisions(
                   company_id,rfq_id,quotation_id,supplier_id,purchase_order_id,
                   award_reason,actor_user_id
               ) VALUES(?,?,?,?,?,?,?)""",
            (payload.company_id, quotation["rfq_id"], payload.quotation_id,
             quotation["supplier_id"], cur.lastrowid, payload.award_reason,
             int(actor["user_id"]) if actor is not None else 0),
        )
        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="rfq", entity_id=quotation["rfq_id"],
            action="rfq.awarded",
            details={
                "quotation_id": payload.quotation_id,
                "supplier_id": quotation["supplier_id"],
                "purchase_order_id": cur.lastrowid,
                "award_decision_id": award_cur.lastrowid,
            },
        )
        write_audit(db, company_id=payload.company_id, actor=actor,
                    entity_type="purchase_order", entity_id=cur.lastrowid,
                    action="purchase_order.created",
                    details={"po_number": payload.po_number,
                             "quotation_id": payload.quotation_id,
                             "contract_id": quotation["contract_id"],
                             "amount_minor": quotation["amount_minor"],
                             "currency": quotation["currency"]})
        result = dict(
            db.execute(
                """SELECT p.*,r.contract_id,c.contract_number,c.title AS contract_title
                   FROM purchase_orders p
                   LEFT JOIN rfqs r ON r.id=p.rfq_id AND r.company_id=p.company_id
                   LEFT JOIN contracts c ON c.id=r.contract_id AND c.company_id=r.company_id
                   WHERE p.id=?""",
                (cur.lastrowid,),
            ).fetchone()
        )
        result["award_decision_id"] = int(award_cur.lastrowid)
        result["award_reason"] = payload.award_reason
        _complete_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation="commercial.purchase-order.create",
            key=idempotency_key,
            status_code=201,
            body=result,
        )
        return result


@router.get("/rfqs/{rfq_id}/award-decision")
def get_rfq_award_decision(
    rfq_id: int,
    company_id: str,
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        row = db.execute(
            """SELECT d.id,d.company_id,d.rfq_id,d.quotation_id,d.supplier_id,
                      s.name AS supplier_name,d.purchase_order_id,p.po_number,
                      d.award_reason,d.actor_user_id,d.created_at
               FROM rfq_award_decisions d
               JOIN suppliers s ON s.id=d.supplier_id AND s.company_id=d.company_id
               JOIN purchase_orders p ON p.id=d.purchase_order_id AND p.company_id=d.company_id
               WHERE d.rfq_id=? AND d.company_id=?""",
            (rfq_id, company_id),
        ).fetchone()
        if row is None:
            rfq = db.execute(
                "SELECT id,status FROM rfqs WHERE id=? AND company_id=?",
                (rfq_id, company_id),
            ).fetchone()
            if rfq is None:
                raise HTTPException(404, "استعلام یافت نشد")
            raise HTTPException(404, "تصمیم انتخاب برنده برای این استعلام ثبت نشده است")
        return dict(row)


@router.post("/purchase-orders/{order_id}/items", status_code=201)
def add_purchase_order_item(
    order_id: int,
    payload: PurchaseOrderItemCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        order = db.execute(
            "SELECT * FROM purchase_orders WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (order_id, payload.company_id),
        ).fetchone()
        if order is None:
            raise HTTPException(404, "سفارش خرید یافت نشد")

        # Include the route resource in the operation scope. The order row lock
        # serializes concurrent inserts on PostgreSQL before the key is claimed.
        replay = _claim_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=f"commercial.purchase-order.item.add:{order_id}",
            key=idempotency_key,
            payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        if order["status"] != "draft":
            raise HTTPException(409, "اقلام فقط پیش از صدور سفارش قابل افزودن هستند")

        description = payload.description
        unit = payload.unit
        stock_item_unit_id = payload.stock_item_unit_id
        if payload.stock_item_id is not None:
            if stock_item_unit_id is None:
                base_unit = db.execute(
                    """SELECT iu.id FROM stock_item_units iu
                       JOIN stock_items i ON i.id=iu.stock_item_id AND i.company_id=iu.company_id
                       WHERE i.id=? AND i.company_id=? AND i.is_active=1
                         AND iu.unit_id=i.base_unit_id AND iu.is_active=1""",
                    (payload.stock_item_id, payload.company_id),
                ).fetchone()
                if base_unit is None:
                    raise HTTPException(404, "کالای فعال یا واحد پایهٔ آن یافت نشد")
                stock_item_unit_id = int(base_unit["id"])
            master = db.execute(
                """SELECT i.id,i.name,i.is_active,iu.id AS stock_item_unit_id,
                          iu.is_active AS unit_is_active,u.code AS unit_code
                   FROM stock_items i
                   JOIN stock_item_units iu
                     ON iu.company_id=i.company_id AND iu.stock_item_id=i.id
                   JOIN stock_units u ON u.company_id=iu.company_id AND u.id=iu.unit_id
                   WHERE i.id=? AND i.company_id=? AND iu.id=?""",
                (payload.stock_item_id, payload.company_id, stock_item_unit_id),
            ).fetchone()
            if master is None:
                raise HTTPException(404, "واحد انتخاب‌شده متعلق به این کالا و شرکت نیست")
            if not master["is_active"] or not master["unit_is_active"]:
                raise HTTPException(409, "کالا یا واحد انتخاب‌شده غیرفعال است")
            description = master["name"]
            unit = master["unit_code"]
        elif stock_item_unit_id is not None:
            raise HTTPException(422, "انتخاب واحد کالایی بدون انتخاب کالا مجاز نیست")
        elif not description.strip() or not unit.strip():
            raise HTTPException(422, "برای قلم آزاد، شرح و واحد الزامی است")

        line_total = _line_total_minor(payload.quantity_milli, payload.unit_price_minor)
        current_total = db.execute(
            "SELECT COALESCE(SUM(line_total_minor),0) AS total FROM purchase_order_items WHERE order_id=?",
            (order_id,),
        ).fetchone()["total"]
        if current_total + line_total > order["amount_minor"]:
            raise HTTPException(409, "جمع اقلام از مبلغ پیشنهاد مبنای سفارش بیشتر می‌شود")
        try:
            cur = db.execute(
                """INSERT INTO purchase_order_items(
                       order_id,company_id,stock_item_id,stock_item_unit_id,
                       item_number,description,quantity_milli,unit,
                       unit_price_minor,line_total_minor
                   ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    order_id, payload.company_id, payload.stock_item_id, stock_item_unit_id,
                    payload.item_number, description, payload.quantity_milli, unit,
                    payload.unit_price_minor, line_total,
                ),
            )
        except Exception as exc:
            _unique_error(exc, "شماره قلم در این سفارش تکراری است")
        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="purchase_order_item", entity_id=cur.lastrowid,
            action="purchase_order.item_added",
            details={
                "order_id": order_id, "item_number": payload.item_number,
                "quantity_milli": payload.quantity_milli,
                "unit": unit, "line_total_minor": line_total,
                "stock_item_id": payload.stock_item_id,
            },
        )
        result = dict(
            db.execute("SELECT * FROM purchase_order_items WHERE id=?", (cur.lastrowid,)).fetchone()
        )
        _complete_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=f"commercial.purchase-order.item.add:{order_id}",
            key=idempotency_key,
            status_code=201,
            body=result,
        )
        return result


@router.get("/purchase-orders/{order_id}/items")
def list_purchase_order_items(
    order_id: int,
    company_id: str,
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        order = db.execute(
            "SELECT id,amount_minor,currency,status FROM purchase_orders WHERE id=? AND company_id=?",
            (order_id, company_id),
        ).fetchone()
        if order is None:
            raise HTTPException(404, "سفارش خرید یافت نشد")
        rows = db.execute(
            """SELECT i.*,
                      COALESCE((SELECT SUM(ri.quantity_milli)
                                FROM purchase_order_receipt_items ri
                                WHERE ri.order_item_id=i.id),0) AS received_quantity_milli,
                      COALESCE((SELECT SUM(rti.quantity_milli)
                                FROM purchase_order_return_items rti
                                JOIN purchase_order_receipt_items ri
                                  ON ri.id=rti.receipt_item_id AND ri.order_id=rti.order_id
                                WHERE ri.order_item_id=i.id),0) AS returned_quantity_milli
               FROM purchase_order_items i
               WHERE i.order_id=?
               ORDER BY i.id""",
            (order_id,),
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["remaining_to_receive_quantity_milli"] = max(
                0, item["quantity_milli"] - item["received_quantity_milli"]
            )
            item["net_received_quantity_milli"] = max(
                0, item["received_quantity_milli"] - item["returned_quantity_milli"]
            )
            items.append(item)
        return {
            "order": dict(order),
            "items": items,
            "items_total_minor": sum(row["line_total_minor"] for row in rows),
            "remaining_to_allocate_minor": order["amount_minor"] - sum(
                row["line_total_minor"] for row in rows
            ),
        }


@router.post("/purchase-orders/{order_id}/issue")
def issue_purchase_order(
    order_id: int,
    company_id: str,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=16, max_length=128),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        replay = _claim_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation="commercial.purchase-order.issue",
            key=idempotency_key,
            payload=PurchaseOrderIssueFingerprint(company_id=company_id, order_id=order_id),
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        order = db.execute(
            "SELECT * FROM purchase_orders WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (order_id, company_id),
        ).fetchone()
        if order is None:
            raise HTTPException(404, "سفارش خرید یافت نشد")
        if order["status"] != "draft":
            raise HTTPException(409, "فقط سفارش پیش‌نویس قابل صدور است")
        item_totals = db.execute(
            """SELECT COUNT(*) AS item_count,COALESCE(SUM(line_total_minor),0) AS total
               FROM purchase_order_items WHERE order_id=?""",
            (order_id,),
        ).fetchone()
        if item_totals["item_count"] == 0:
            raise HTTPException(409, "پیش از صدور سفارش، حداقل یک قلم ثبت کنید")
        if item_totals["total"] != order["amount_minor"]:
            raise HTTPException(409, "جمع مبلغ اقلام باید دقیقاً با مبلغ سفارش برابر باشد")
        db.execute("UPDATE purchase_orders SET status='issued' WHERE id=?", (order_id,))
        write_audit(db, company_id=company_id, actor=actor,
                    entity_type="purchase_order", entity_id=order_id,
                    action="purchase_order.issued",
                    details={"from": "draft", "to": "issued"})
        result = {"id": order_id, "status": "issued"}
        _complete_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation="commercial.purchase-order.issue",
            key=idempotency_key,
            status_code=200,
            body=result,
        )
        return result



class WarehouseCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    warehouse_code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=240)
    location: str = Field(default="", max_length=500)
    is_default: bool = False


class StockUnitCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    code: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=1, max_length=120)
    dimension: str = Field(pattern=r"^(count|mass|volume|length|area|time|other)$")

    @field_validator("company_id", "code", "name", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.upper()


class StockItemCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    sku: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=2000)
    category: str = Field(default="", max_length=120)
    base_unit_id: int = Field(gt=0)


class StockItemPatch(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    name: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None


class StockItemUnitCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    unit_id: int = Field(gt=0)
    to_base_numerator: int = Field(gt=0, le=1000000000)
    to_base_denominator: int = Field(gt=0, le=1000000000)


class StockItemUpdateIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    stock_item_id: int = Field(gt=0)
    changes: dict[str, Any]


class StockItemUnitIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    stock_item_id: int = Field(gt=0)
    unit_id: int = Field(gt=0)
    to_base_numerator: int = Field(gt=0, le=1000000000)
    to_base_denominator: int = Field(gt=0, le=1000000000)


class StockTransferItemCreate(BaseModel):
    stock_item_id: int = Field(gt=0)
    quantity_milli: int = Field(gt=0, le=9000000000000000)


class StockTransferCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    transfer_number: str = Field(min_length=1, max_length=100)
    source_warehouse_id: int = Field(gt=0)
    destination_warehouse_id: int = Field(gt=0)
    notes: str = Field(default="", max_length=4000)
    items: list[StockTransferItemCreate] = Field(min_length=1, max_length=200)


class PurchaseReceiptItemCreate(BaseModel):
    order_item_id: int = Field(gt=0)
    quantity_milli: int = Field(gt=0)


class PurchaseReceiptCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    receipt_number: str = Field(min_length=1, max_length=100)
    amount_minor: int = Field(gt=0)
    warehouse_id: int = Field(gt=0)
    notes: str = Field(default="", max_length=4000)
    items: list[PurchaseReceiptItemCreate] = Field(min_length=1)


class ReceiptQualityUpdate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    quality_status: str = Field(pattern=r"^(accepted|quarantined|rejected)$")
    note: str = Field(default="", max_length=2000)


class ReceiptQualityIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    order_id: int = Field(gt=0)
    receipt_id: int = Field(gt=0)
    receipt_item_id: int = Field(gt=0)
    quality_status: Literal["accepted", "quarantined", "rejected"]
    note: str = Field(default="", max_length=2000)


class PurchaseReturnItemCreate(BaseModel):
    receipt_item_id: int = Field(gt=0)
    quantity_milli: int = Field(gt=0, le=9000000000000000)


class PurchaseReturnCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    return_number: str = Field(min_length=1, max_length=100)
    amount_minor: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=4000)
    items: list[PurchaseReturnItemCreate] = Field(min_length=1)


@router.post("/stock-units", status_code=201)
def create_stock_unit(
    payload: StockUnitCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "manager")
        operation = "commercial.stock-unit.create"
        replay = _claim_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        try:
            cur = db.execute(
                "INSERT INTO stock_units(company_id,code,name,dimension) VALUES(?,?,?,?)",
                (payload.company_id, payload.code, payload.name, payload.dimension),
            )
        except Exception as exc:
            _unique_error(exc, "کد واحد اندازه‌گیری در این شرکت تکراری است")
        unit = dict(db.execute("SELECT * FROM stock_units WHERE id=?", (cur.lastrowid,)).fetchone())
        write_audit(
            db, company_id=payload.company_id, actor=actor, entity_type="stock_unit",
            entity_id=cur.lastrowid, action="stock_unit.created",
            details={"code": unit["code"], "dimension": unit["dimension"]},
        )
        _complete_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            status_code=201,
            body=unit,
        )
        return unit


@router.get("/stock-units")
def list_stock_units(
    company_id: str, active_only: bool = True, actor: dict | None = Depends(current_actor_optional)
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        where = " AND is_active=1" if active_only else ""
        rows = db.execute(
            f"SELECT * FROM stock_units WHERE company_id=?{where} ORDER BY code,id",
            (company_id,),
        ).fetchall()
        return [dict(row) for row in rows]


@router.post("/stock-items", status_code=201)
def create_stock_item(
    payload: StockItemCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        operation = "commercial.stock-item.create"
        replay = _claim_idempotency(
            db, company_id=payload.company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code, content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        unit = db.execute(
            "SELECT id FROM stock_units WHERE id=? AND company_id=? AND is_active=1",
            (payload.base_unit_id, payload.company_id),
        ).fetchone()
        if unit is None:
            raise HTTPException(404, "واحد پایه در شرکت انتخاب‌شده یافت نشد یا غیرفعال است")
        try:
            cur = db.execute(
                """INSERT INTO stock_items(company_id,sku,name,description,category,base_unit_id)
                   VALUES(?,?,?,?,?,?)""",
                (payload.company_id, payload.sku.strip().upper(), payload.name.strip(),
                 payload.description, payload.category, payload.base_unit_id),
            )
        except Exception as exc:
            _unique_error(exc, "شناسه کالا (SKU) در این شرکت تکراری است")
        stock_item_id = cur.lastrowid
        # Capture the product identity before any subsequent insert changes PostgreSQL LASTVAL().
        db.execute(
            """INSERT INTO stock_item_units(
                   company_id,stock_item_id,unit_id,to_base_numerator,to_base_denominator,is_active
               ) VALUES(?,?,?,1,1,1)""",
            (payload.company_id, stock_item_id, payload.base_unit_id),
        )
        item = db.execute(
            """SELECT i.*,u.code AS base_unit_code,u.name AS base_unit_name
               FROM stock_items i JOIN stock_units u
                 ON u.id=i.base_unit_id AND u.company_id=i.company_id
               WHERE i.id=? AND i.company_id=?""",
            (stock_item_id, payload.company_id),
        ).fetchone()
        result = dict(item)
        write_audit(
            db, company_id=payload.company_id, actor=actor, entity_type="stock_item",
            entity_id=stock_item_id, action="stock_item.created",
            details={"sku": payload.sku.strip().upper(), "base_unit_id": payload.base_unit_id},
        )
        _complete_idempotency(
            db, company_id=payload.company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=201, body=result,
        )
        return result


@router.get("/stock-items")
def list_stock_items(
    response: Response,
    company_id: str,
    active_only: bool = True,
    limit: int = Query(default=250, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        where = " AND i.is_active=1" if active_only else ""
        parameters: list[object] = [company_id]
        total = db.execute(
            "SELECT COUNT(*) AS total FROM stock_items i WHERE i.company_id=?" + where,
            parameters,
        ).fetchone()["total"]
        rows = db.execute(
            f"""SELECT i.*,u.code AS base_unit_code,u.name AS base_unit_name,u.dimension AS base_unit_dimension
                FROM stock_items i JOIN stock_units u
                  ON u.id=i.base_unit_id AND u.company_id=i.company_id
                WHERE i.company_id=?{where} ORDER BY i.sku,i.id LIMIT ? OFFSET ?""",
            [*parameters, limit, offset],
        ).fetchall()
        _set_catalog_page_headers(response, total, limit, offset, len(rows))
        return [dict(row) for row in rows]


@router.patch("/stock-items/{stock_item_id}")
def update_stock_item(
    stock_item_id: int,
    payload: StockItemPatch,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    changes = payload.model_dump(exclude={"company_id"}, exclude_unset=True)
    if not changes:
        raise HTTPException(422, "حداقل یک فیلد برای تغییر لازم است")
    allowed = {"name", "description", "category", "is_active"}
    if set(changes) - allowed:
        raise HTTPException(422, "فیلد غیرمجاز برای ویرایش کالا")
    if "is_active" in changes:
        changes["is_active"] = 1 if changes["is_active"] else 0
    fingerprint = StockItemUpdateIdempotency(
        company_id=payload.company_id, stock_item_id=stock_item_id, changes=changes,
    )
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        operation = "commercial.stock-item.update"
        replay = _claim_idempotency(
            db, company_id=payload.company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code, content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        existing = db.execute(
            "SELECT * FROM stock_items WHERE id=? AND company_id=?",
            (stock_item_id, payload.company_id),
        ).fetchone()
        if existing is None:
            raise HTTPException(404, "کالا در شرکت انتخاب‌شده یافت نشد")
        effective_changes = {
            key: value for key, value in changes.items()
            if existing[key] != value
        }
        if effective_changes:
            assignments = ",".join(f"{column}=?" for column in effective_changes)
            params = [*effective_changes.values(), stock_item_id, payload.company_id]
            db.execute(
                f"UPDATE stock_items SET {assignments} WHERE id=? AND company_id=?", params
            )
            write_audit(
                db, company_id=payload.company_id, actor=actor, entity_type="stock_item",
                entity_id=stock_item_id, action="stock_item.updated",
                details={"changed_fields": sorted(effective_changes),
                         "is_active": effective_changes.get("is_active")},
            )
        result = dict(db.execute(
            """SELECT i.*,u.code AS base_unit_code,u.name AS base_unit_name
               FROM stock_items i JOIN stock_units u
                 ON u.id=i.base_unit_id AND u.company_id=i.company_id
               WHERE i.id=? AND i.company_id=?""",
            (stock_item_id, payload.company_id),
        ).fetchone())
        _complete_idempotency(
            db, company_id=payload.company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=200, body=result,
        )
        return result


@router.post("/stock-items/{stock_item_id}/units", status_code=201)
def add_stock_item_unit(
    stock_item_id: int,
    payload: StockItemUnitCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        fingerprint = StockItemUnitIdempotency(
            company_id=payload.company_id, stock_item_id=stock_item_id,
            unit_id=payload.unit_id, to_base_numerator=payload.to_base_numerator,
            to_base_denominator=payload.to_base_denominator,
        )
        operation = "commercial.stock-item.unit.create"
        replay = _claim_idempotency(
            db, company_id=payload.company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code, content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        item = db.execute(
            """SELECT i.id,i.is_active,base_u.dimension AS base_dimension
               FROM stock_items i JOIN stock_units base_u
                 ON base_u.id=i.base_unit_id AND base_u.company_id=i.company_id
               WHERE i.id=? AND i.company_id=?""",
            (stock_item_id, payload.company_id),
        ).fetchone()
        unit = db.execute(
            "SELECT id,code,dimension,is_active FROM stock_units WHERE id=? AND company_id=?",
            (payload.unit_id, payload.company_id),
        ).fetchone()
        if item is None or unit is None:
            raise HTTPException(404, "کالا یا واحد در شرکت انتخاب‌شده یافت نشد")
        if not item["is_active"] or not unit["is_active"]:
            raise HTTPException(409, "کالا و واحد باید فعال باشند")
        if item["base_dimension"] != unit["dimension"]:
            raise HTTPException(422, "واحد انتخاب‌شده با بُعد واحد پایه هم‌خوانی ندارد")
        try:
            cur = db.execute(
                """INSERT INTO stock_item_units(
                       company_id,stock_item_id,unit_id,to_base_numerator,to_base_denominator
                   ) VALUES(?,?,?,?,?)""",
                (payload.company_id, stock_item_id, payload.unit_id,
                 payload.to_base_numerator, payload.to_base_denominator),
            )
        except Exception as exc:
            _unique_error(exc, "این واحد برای کالا قبلاً تعریف شده است")
        row = db.execute(
            """SELECT iu.*,u.code AS unit_code,u.name AS unit_name,u.dimension
               FROM stock_item_units iu JOIN stock_units u
                 ON u.id=iu.unit_id AND u.company_id=iu.company_id
               WHERE iu.id=? AND iu.company_id=?""",
            (cur.lastrowid, payload.company_id),
        ).fetchone()
        result = dict(row)
        write_audit(
            db, company_id=payload.company_id, actor=actor, entity_type="stock_item_unit",
            entity_id=cur.lastrowid, action="stock_item.unit_added",
            details={"stock_item_id": stock_item_id, "unit_id": payload.unit_id,
                     "to_base_numerator": payload.to_base_numerator,
                     "to_base_denominator": payload.to_base_denominator},
        )
        _complete_idempotency(
            db, company_id=payload.company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=201, body=result,
        )
        return result


@router.get("/stock-items/{stock_item_id}/units")
def list_stock_item_units(
    stock_item_id: int, company_id: str, active_only: bool = True,
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        item = db.execute(
            "SELECT id,base_unit_id FROM stock_items WHERE id=? AND company_id=?",
            (stock_item_id, company_id),
        ).fetchone()
        if item is None:
            raise HTTPException(404, "کالا در شرکت انتخاب‌شده یافت نشد")
        where = " AND iu.is_active=1 AND u.is_active=1" if active_only else ""
        rows = db.execute(
            f"""SELECT iu.id,iu.stock_item_id,iu.unit_id,iu.to_base_numerator,iu.to_base_denominator,
                       iu.is_active,u.code AS unit_code,u.name AS unit_name,u.dimension,
                       CASE WHEN iu.unit_id=? THEN 1 ELSE 0 END AS is_base
                FROM stock_item_units iu JOIN stock_units u
                  ON u.id=iu.unit_id AND u.company_id=iu.company_id
                WHERE iu.company_id=? AND iu.stock_item_id=?{where}
                ORDER BY is_base DESC,u.code,iu.id""",
            (item["base_unit_id"], company_id, stock_item_id),
        ).fetchall()
        return [dict(row) for row in rows]


@router.post("/warehouses", status_code=201)
def create_warehouse(
    payload: WarehouseCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "manager")
        operation = "commercial.warehouse.create"
        replay = _claim_idempotency(
            db, company_id=payload.company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code, content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        if is_postgres():
            db.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (payload.company_id,))
        existing = db.execute(
            "SELECT COUNT(*) AS total FROM warehouses WHERE company_id=?",
            (payload.company_id,),
        ).fetchone()["total"]
        is_default = bool(payload.is_default or existing == 0)
        if is_default:
            db.execute("UPDATE warehouses SET is_default=0 WHERE company_id=?", (payload.company_id,))
        try:
            cur = db.execute(
                """INSERT INTO warehouses(company_id,warehouse_code,name,location,is_default)
                   VALUES(?,?,?,?,?)""",
                (payload.company_id,payload.warehouse_code,payload.name,payload.location,1 if is_default else 0),
            )
        except Exception as exc:
            _unique_error(exc, "کد انبار در این شرکت تکراری است")
        row = dict(db.execute("SELECT * FROM warehouses WHERE id=?", (cur.lastrowid,)).fetchone())
        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="warehouse", entity_id=cur.lastrowid, action="warehouse.created",
            details={"warehouse_code":payload.warehouse_code,"name":payload.name,"is_default":is_default},
        )
        _complete_idempotency(
            db, company_id=payload.company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=201, body=row,
        )
        return row


@router.get("/warehouses")
def list_warehouses(company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        rows = db.execute(
            "SELECT * FROM warehouses WHERE company_id=? ORDER BY is_default DESC,name,id",
            (company_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def _warehouse_inventory_ctes(
    company_id: str, warehouse_id: int | None = None
) -> tuple[str, list[object]]:
    receipt_filter = ""
    receipt_parameters: list[object] = [company_id]
    transfer_filter = ""
    transfer_parameters: list[object] = [company_id, company_id, company_id]
    if warehouse_id is not None:
        receipt_filter = " AND w.id=?"
        receipt_parameters.append(warehouse_id)
        transfer_filter = " AND movement.warehouse_id=?"
        transfer_parameters.append(warehouse_id)

    ctes = f"""WITH receipt_rows AS (
        SELECT w.id AS warehouse_id,w.warehouse_code,w.name AS warehouse_name,
               si.id AS stock_item_id,
               CASE WHEN si.id IS NULL THEN oi.id ELSE 0 END AS source_item_id,
               CASE WHEN si.id IS NULL THEN oi.item_number ELSE si.sku END AS item_number,
               CASE WHEN si.id IS NULL THEN oi.description ELSE si.name END AS description,
               CASE WHEN si.id IS NULL THEN oi.unit ELSE base_u.code END AS unit,
               SUM(CASE WHEN item_u.id IS NULL THEN ri.quantity_milli
                        ELSE CAST(ROUND(1.0*ri.quantity_milli*item_u.to_base_numerator
                                        /item_u.to_base_denominator) AS BIGINT) END)
                   AS received_quantity_milli,
               SUM(CASE WHEN item_u.id IS NULL THEN COALESCE(ret.returned_quantity_milli,0)
                        ELSE CAST(ROUND(1.0*COALESCE(ret.returned_quantity_milli,0)
                                        *item_u.to_base_numerator/item_u.to_base_denominator) AS BIGINT) END)
                   AS returned_quantity_milli,
               SUM(CASE WHEN ri.quality_status='accepted' THEN
                   CASE WHEN item_u.id IS NULL THEN ri.quantity_milli
                        ELSE CAST(ROUND(1.0*ri.quantity_milli*item_u.to_base_numerator
                                        /item_u.to_base_denominator) AS BIGINT) END
                   ELSE 0 END) AS accepted_quantity_milli,
               SUM(CASE WHEN ri.quality_status='pending' THEN
                   CASE WHEN item_u.id IS NULL THEN ri.quantity_milli
                        ELSE CAST(ROUND(1.0*ri.quantity_milli*item_u.to_base_numerator
                                        /item_u.to_base_denominator) AS BIGINT) END
                   ELSE 0 END) AS pending_quality_quantity_milli,
               SUM(CASE WHEN ri.quality_status='quarantined' THEN
                   CASE WHEN item_u.id IS NULL THEN ri.quantity_milli
                        ELSE CAST(ROUND(1.0*ri.quantity_milli*item_u.to_base_numerator
                                        /item_u.to_base_denominator) AS BIGINT) END
                   ELSE 0 END) AS quarantined_quantity_milli,
               SUM(CASE WHEN ri.quality_status='rejected' THEN
                   CASE WHEN item_u.id IS NULL THEN ri.quantity_milli
                        ELSE CAST(ROUND(1.0*ri.quantity_milli*item_u.to_base_numerator
                                        /item_u.to_base_denominator) AS BIGINT) END
                   ELSE 0 END) AS rejected_quantity_milli,
               SUM(CASE WHEN ri.quality_status='accepted' THEN
                   CASE WHEN item_u.id IS NULL
                        THEN ri.quantity_milli-COALESCE(ret.returned_quantity_milli,0)
                        ELSE CAST(ROUND(1.0*ri.quantity_milli*item_u.to_base_numerator
                                       /item_u.to_base_denominator) AS BIGINT)
                           - CAST(ROUND(1.0*COALESCE(ret.returned_quantity_milli,0)
                                       *item_u.to_base_numerator/item_u.to_base_denominator) AS BIGINT) END
                   ELSE 0 END) AS on_hand_quantity_milli,
               0 AS transferred_in_quantity_milli,
               0 AS transferred_out_quantity_milli
        FROM warehouses w
        JOIN purchase_orders p ON p.company_id=w.company_id
        JOIN purchase_order_receipts r ON r.order_id=p.id AND r.warehouse_id=w.id
        JOIN purchase_order_receipt_items ri ON ri.order_id=p.id AND ri.receipt_id=r.id
        JOIN purchase_order_items oi ON oi.order_id=p.id AND oi.id=ri.order_item_id
        LEFT JOIN stock_items si ON si.id=oi.stock_item_id AND si.company_id=oi.company_id
        LEFT JOIN stock_item_units item_u ON item_u.id=oi.stock_item_unit_id
             AND item_u.company_id=oi.company_id AND item_u.stock_item_id=oi.stock_item_id
        LEFT JOIN stock_units base_u ON base_u.id=si.base_unit_id AND base_u.company_id=si.company_id
        LEFT JOIN (
            SELECT receipt_item_id,SUM(quantity_milli) AS returned_quantity_milli
            FROM purchase_order_return_items GROUP BY receipt_item_id
        ) ret ON ret.receipt_item_id=ri.id
        WHERE w.company_id=?{receipt_filter}
        GROUP BY w.id,w.warehouse_code,w.name,si.id,si.sku,si.name,base_u.code,
                 CASE WHEN si.id IS NULL THEN oi.id ELSE 0 END,
                 CASE WHEN si.id IS NULL THEN oi.item_number ELSE si.sku END,
                 CASE WHEN si.id IS NULL THEN oi.description ELSE si.name END,
                 CASE WHEN si.id IS NULL THEN oi.unit ELSE base_u.code END
    ),
    transfer_rows AS (
        SELECT movement.warehouse_id,w.warehouse_code,w.name AS warehouse_name,
               movement.stock_item_id,0 AS source_item_id,
               i.sku AS item_number,i.name AS description,u.code AS unit,
               0 AS received_quantity_milli,
               0 AS returned_quantity_milli,
               0 AS accepted_quantity_milli,
               0 AS pending_quality_quantity_milli,
               0 AS quarantined_quantity_milli,
               0 AS rejected_quantity_milli,
               SUM(movement.transferred_in-movement.transferred_out) AS on_hand_quantity_milli,
               SUM(movement.transferred_in) AS transferred_in_quantity_milli,
               SUM(movement.transferred_out) AS transferred_out_quantity_milli
        FROM (
            SELECT t.destination_warehouse_id AS warehouse_id,ti.stock_item_id,
                   ti.quantity_milli AS transferred_in,0 AS transferred_out
            FROM stock_transfer_items ti JOIN stock_transfers t
              ON t.id=ti.transfer_id AND t.company_id=ti.company_id
            WHERE t.company_id=? AND t.status='posted'
            UNION ALL
            SELECT t.source_warehouse_id AS warehouse_id,ti.stock_item_id,
                   0 AS transferred_in,ti.quantity_milli AS transferred_out
            FROM stock_transfer_items ti JOIN stock_transfers t
              ON t.id=ti.transfer_id AND t.company_id=ti.company_id
            WHERE t.company_id=? AND t.status='posted'
        ) movement
        JOIN warehouses w ON w.id=movement.warehouse_id AND w.company_id=?
        JOIN stock_items i ON i.id=movement.stock_item_id AND i.company_id=w.company_id
        JOIN stock_units u ON u.id=i.base_unit_id AND u.company_id=i.company_id
        WHERE 1=1{transfer_filter}
        GROUP BY movement.warehouse_id,w.warehouse_code,w.name,movement.stock_item_id,
                 i.sku,i.name,u.code
    ),
    combined AS (
        SELECT warehouse_id,warehouse_code,warehouse_name,stock_item_id,source_item_id,
               item_number,description,unit,received_quantity_milli,returned_quantity_milli,
               accepted_quantity_milli,pending_quality_quantity_milli,
               quarantined_quantity_milli,rejected_quantity_milli,on_hand_quantity_milli,
               transferred_in_quantity_milli,transferred_out_quantity_milli
        FROM receipt_rows
        UNION ALL
        SELECT warehouse_id,warehouse_code,warehouse_name,stock_item_id,source_item_id,
               item_number,description,unit,received_quantity_milli,returned_quantity_milli,
               accepted_quantity_milli,pending_quality_quantity_milli,
               quarantined_quantity_milli,rejected_quantity_milli,on_hand_quantity_milli,
               transferred_in_quantity_milli,transferred_out_quantity_milli
        FROM transfer_rows
    ),
    inventory_rows AS (
        SELECT warehouse_id,warehouse_code,warehouse_name,stock_item_id,source_item_id,
               item_number,description,unit,
               SUM(received_quantity_milli) AS received_quantity_milli,
               SUM(returned_quantity_milli) AS returned_quantity_milli,
               SUM(accepted_quantity_milli) AS accepted_quantity_milli,
               SUM(pending_quality_quantity_milli) AS pending_quality_quantity_milli,
               SUM(quarantined_quantity_milli) AS quarantined_quantity_milli,
               SUM(rejected_quantity_milli) AS rejected_quantity_milli,
               SUM(on_hand_quantity_milli) AS on_hand_quantity_milli,
               SUM(transferred_in_quantity_milli) AS transferred_in_quantity_milli,
               SUM(transferred_out_quantity_milli) AS transferred_out_quantity_milli
        FROM combined
        GROUP BY warehouse_id,warehouse_code,warehouse_name,stock_item_id,source_item_id,
                 item_number,description,unit
    )"""
    return ctes, [*receipt_parameters, *transfer_parameters]


def _inventory_order_by() -> str:
    return "warehouse_code,item_number,COALESCE(stock_item_id,0),source_item_id"


def _warehouse_inventory_rows(
    db, company_id: str, warehouse_id: int | None = None
) -> list[dict]:
    ctes, parameters = _warehouse_inventory_ctes(company_id, warehouse_id)
    rows = db.execute(
        ctes + f" SELECT * FROM inventory_rows ORDER BY {_inventory_order_by()}",
        parameters,
    ).fetchall()
    return [dict(row) for row in rows]


def _warehouse_inventory_page(
    db, company_id: str, warehouse_id: int | None, limit: int, offset: int
) -> tuple[list[dict], int]:
    ctes, parameters = _warehouse_inventory_ctes(company_id, warehouse_id)
    rows = db.execute(
        ctes
        + f""",
        total AS (SELECT COUNT(*) AS total_count FROM inventory_rows),
        page AS (
            SELECT * FROM inventory_rows
            ORDER BY {_inventory_order_by()}
            LIMIT ? OFFSET ?
        )
        SELECT page.*,total.total_count
        FROM total LEFT JOIN page ON TRUE
        ORDER BY page.warehouse_code,page.item_number,
                 COALESCE(page.stock_item_id,0),page.source_item_id""",
        [*parameters, limit, offset],
    ).fetchall()
    total = int(rows[0]["total_count"] or 0) if rows else 0
    page_rows = []
    for row in rows:
        item = dict(row)
        if item.get("warehouse_id") is None:
            continue
        item.pop("total_count", None)
        page_rows.append(item)
    return page_rows, total


@router.get("/inventory")
def list_inventory(
    response: Response,
    company_id: str,
    warehouse_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=250, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    actor: dict | None = Depends(current_actor_optional),
):
    """Net stock by warehouse, after supplier returns and immutable internal transfers."""
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        if warehouse_id is not None and db.execute(
            "SELECT 1 FROM warehouses WHERE id=? AND company_id=?", (warehouse_id, company_id)
        ).fetchone() is None:
            raise HTTPException(404, "انبار متعلق به شرکت انتخاب‌شده یافت نشد")
        rows, total = _warehouse_inventory_page(db, company_id, warehouse_id, limit, offset)
        _set_catalog_page_headers(response, total, limit, offset, len(rows))
        return rows


def _lock_inventory_warehouses(db, company_id: str, warehouse_ids: list[int]) -> None:
    if not is_postgres():
        return
    for warehouse_id in sorted(set(warehouse_ids)):
        row = db.execute(
            "SELECT id FROM warehouses WHERE id=? AND company_id=? FOR UPDATE",
            (warehouse_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "انبار متعلق به شرکت انتخاب‌شده یافت نشد")


@router.post("/stock-transfers", status_code=201)
def create_stock_transfer(
    payload: StockTransferCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=16, max_length=128),
):
    """Post an atomic catalog-item transfer using base-unit quantities."""
    if payload.source_warehouse_id == payload.destination_warehouse_id:
        raise HTTPException(422, "انبار مبدأ و مقصد باید متفاوت باشند")
    item_ids = [item.stock_item_id for item in payload.items]
    if not _unique_ints(item_ids):
        raise HTTPException(422, "هر کالا در یک حواله انتقال فقط یک بار ثبت شود")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        replay = _claim_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation="commercial.stock-transfer.create",
            key=idempotency_key,
            payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        _lock_inventory_warehouses(
            db, payload.company_id, [payload.source_warehouse_id, payload.destination_warehouse_id]
        )
        warehouses = db.execute(
            """SELECT id,warehouse_code,name,is_active FROM warehouses
               WHERE company_id=? AND id IN (?,?)""",
            (payload.company_id, payload.source_warehouse_id, payload.destination_warehouse_id),
        ).fetchall()
        by_warehouse = {int(row["id"]): row for row in warehouses}
        if len(by_warehouse) != 2 or any(int(by_warehouse[w]["is_active"]) != 1 for w in by_warehouse):
            raise HTTPException(404, "هر دو انبار باید فعال و متعلق به همین شرکت باشند")
        products = db.execute(
            f"""SELECT i.id,i.sku,i.name,i.is_active,u.code AS base_unit_code
                FROM stock_items i JOIN stock_units u
                  ON u.id=i.base_unit_id AND u.company_id=i.company_id
                WHERE i.company_id=? AND i.id IN ({','.join('?' for _ in item_ids)})""",
            [payload.company_id, *item_ids],
        ).fetchall()
        by_product = {int(row["id"]): row for row in products}
        if len(by_product) != len(item_ids):
            raise HTTPException(404, "یک یا چند کالا در کاتالوگ همین شرکت یافت نشد")
        if any(not int(by_product[item_id]["is_active"]) for item_id in item_ids):
            raise HTTPException(409, "انتقال کالای غیرفعال مجاز نیست")

        source_balances = {
            int(row["stock_item_id"]): int(row["on_hand_quantity_milli"] or 0)
            for row in _warehouse_inventory_rows(db, payload.company_id, payload.source_warehouse_id)
            if row["stock_item_id"] is not None
        }
        for item in payload.items:
            available = source_balances.get(item.stock_item_id, 0)
            if item.quantity_milli > available:
                product = by_product[item.stock_item_id]
                raise HTTPException(
                    409,
                    f"موجودی قابل انتقال کالای {product['sku']} کافی نیست؛ موجودی قابل مصرف: {available} هزارم {product['base_unit_code']}",
                )

        try:
            cur = db.execute(
                """INSERT INTO stock_transfers(
                       company_id,transfer_number,source_warehouse_id,destination_warehouse_id,notes,status
                   ) VALUES(?,?,?,?,?,'posted')""",
                (payload.company_id,payload.transfer_number,payload.source_warehouse_id,
                 payload.destination_warehouse_id,payload.notes.strip()),
            )
        except Exception as exc:
            _unique_error(exc, "شماره حواله انتقال در این شرکت تکراری است")
        transfer_id = cur.lastrowid
        for item in payload.items:
            product = by_product[item.stock_item_id]
            try:
                db.execute(
                    """INSERT INTO stock_transfer_items(
                           company_id,transfer_id,stock_item_id,sku_snapshot,name_snapshot,unit_snapshot,quantity_milli
                       ) VALUES(?,?,?,?,?,?,?)""",
                    (payload.company_id,transfer_id,item.stock_item_id,product["sku"],
                     product["name"],product["base_unit_code"],item.quantity_milli),
                )
            except Exception as exc:
                if "insufficient available stock" in str(exc):
                    raise HTTPException(409, "موجودی قابل مصرف برای انتقال کافی نیست") from exc
                raise
        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="stock_transfer", entity_id=transfer_id,
            action="stock_transfer.posted",
            details={
                "transfer_number": payload.transfer_number,
                "source_warehouse_id": payload.source_warehouse_id,
                "destination_warehouse_id": payload.destination_warehouse_id,
                "item_count": len(payload.items),
                "total_quantity_milli": sum(item.quantity_milli for item in payload.items),
            },
        )
        result = dict(db.execute(
            "SELECT * FROM stock_transfers WHERE id=? AND company_id=?",
            (transfer_id,payload.company_id),
        ).fetchone())
        result["items"] = [dict(row) for row in db.execute(
            """SELECT * FROM stock_transfer_items
               WHERE transfer_id=? AND company_id=? ORDER BY id""",
            (transfer_id,payload.company_id),
        ).fetchall()]
        result["source_warehouse_code"] = by_warehouse[payload.source_warehouse_id]["warehouse_code"]
        result["destination_warehouse_code"] = by_warehouse[payload.destination_warehouse_id]["warehouse_code"]
        _complete_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation="commercial.stock-transfer.create",
            key=idempotency_key,
            status_code=201,
            body=result,
        )
        return result


@router.get("/stock-transfers")
def list_stock_transfers(
    company_id: str, limit: int = Query(default=100, ge=1, le=500),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        headers = db.execute(
            """SELECT t.*,src.warehouse_code AS source_warehouse_code,src.name AS source_warehouse_name,
                      dst.warehouse_code AS destination_warehouse_code,dst.name AS destination_warehouse_name
               FROM stock_transfers t
               JOIN warehouses src ON src.id=t.source_warehouse_id AND src.company_id=t.company_id
               JOIN warehouses dst ON dst.id=t.destination_warehouse_id AND dst.company_id=t.company_id
               WHERE t.company_id=? ORDER BY t.id DESC LIMIT ?""",
            (company_id,limit),
        ).fetchall()
        results = []
        for header in headers:
            transfer = dict(header)
            transfer["items"] = [dict(row) for row in db.execute(
                """SELECT id,stock_item_id,sku_snapshot,name_snapshot,unit_snapshot,quantity_milli
                   FROM stock_transfer_items WHERE company_id=? AND transfer_id=? ORDER BY id""",
                (company_id,transfer["id"]),
            ).fetchall()]
            results.append(transfer)
        return results


def _unique_ints(values: list[int]) -> bool:
    return len(set(values)) == len(values)


@router.post("/purchase-orders/{order_id}/receipts", status_code=201)
def record_purchase_receipt(
    order_id: int,
    payload: PurchaseReceiptCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=16, max_length=128),
):
    """Record a receipt allocated to order items; both value and quantity limits apply."""
    item_ids = [item.order_item_id for item in payload.items]
    if not _unique_ints(item_ids):
        raise HTTPException(422, "قلم سفارش در یک رسید نباید تکرار شود")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        replay = _claim_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=f"commercial.purchase-receipt.create:{order_id}",
            key=idempotency_key,
            payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        order = db.execute(
            "SELECT * FROM purchase_orders WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (order_id, payload.company_id),
        ).fetchone()
        if order is None:
            raise HTTPException(404, "سفارش خرید یافت نشد")
        if order["status"] not in ("issued", "received"):
            raise HTTPException(409, "فقط سفارش صادرشده قابل ثبت رسید است")

        warehouse = db.execute(
            """SELECT id,warehouse_code,name FROM warehouses
               WHERE id=? AND company_id=? AND is_active=1""",
            (payload.warehouse_id,payload.company_id),
        ).fetchone()
        if warehouse is None:
            raise HTTPException(404, "انبار فعال متعلق به این شرکت یافت نشد")

        placeholders = ",".join("?" for _ in item_ids)
        order_items = db.execute(
            f"""SELECT id,item_number,description,quantity_milli,unit,unit_price_minor
                FROM purchase_order_items
                WHERE order_id=? AND id IN ({placeholders})""",
            [order_id, *item_ids],
        ).fetchall()
        by_id = {row["id"]: row for row in order_items}
        if len(by_id) != len(item_ids):
            raise HTTPException(404, "یک یا چند قلم متعلق به این سفارش نیست")

        allocated: list[dict] = []
        calculated_amount = 0
        for request_item in payload.items:
            order_item = by_id[request_item.order_item_id]
            already_received = db.execute(
                """SELECT COALESCE(SUM(quantity_milli),0) AS total
                   FROM purchase_order_receipt_items WHERE order_item_id=?""",
                (request_item.order_item_id,),
            ).fetchone()["total"]
            if already_received + request_item.quantity_milli > order_item["quantity_milli"]:
                raise HTTPException(
                    409,
                    f"مقدار تحویل قلم {order_item['item_number']} از مقدار سفارش بیشتر است",
                )
            line_amount = _line_total_minor(
                request_item.quantity_milli, order_item["unit_price_minor"]
            )
            calculated_amount += line_amount
            allocated.append({
                "order_item_id": request_item.order_item_id,
                "quantity_milli": request_item.quantity_milli,
                "amount_minor": line_amount,
            })

        if calculated_amount <= 0:
            raise HTTPException(422, "مبلغ رسید باید بزرگ‌تر از صفر باشد")
        if calculated_amount != payload.amount_minor:
            raise HTTPException(
                422,
                "مبلغ رسید باید با جمع مبلغ اقلام تحویلی برابر باشد",
            )

        received = db.execute(
            "SELECT COALESCE(SUM(amount_minor),0) AS total FROM purchase_order_receipts WHERE order_id=?",
            (order_id,),
        ).fetchone()["total"]
        if received + calculated_amount > order["amount_minor"]:
            raise HTTPException(409, "مبلغ رسید از مانده قابل دریافت سفارش بیشتر است")

        try:
            cur = db.execute(
                """INSERT INTO purchase_order_receipts(
                       order_id,warehouse_id,receipt_number,amount_minor,notes
                   ) VALUES(?,?,?,?,?)""",
                (order_id,payload.warehouse_id,payload.receipt_number,calculated_amount,payload.notes),
            )
        except Exception as exc:
            _unique_error(exc, "شماره رسید برای این سفارش تکراری است")

        receipt_id = cur.lastrowid
        for item in allocated:
            db.execute(
                """INSERT INTO purchase_order_receipt_items(
                       order_id,receipt_id,order_item_id,quantity_milli,amount_minor,quality_status
                   ) VALUES(?,?,?,?,?,'pending')""",
                (
                    order_id, receipt_id, item["order_item_id"],
                    item["quantity_milli"], item["amount_minor"],
                ),
            )

        total_received = received + calculated_amount
        new_status = "received" if total_received == order["amount_minor"] else "issued"
        db.execute("UPDATE purchase_orders SET status=? WHERE id=?", (new_status, order_id))
        receipt = dict(db.execute(
            "SELECT * FROM purchase_order_receipts WHERE id=?", (receipt_id,)
        ).fetchone())
        receipt_items = db.execute(
            """SELECT ri.*,oi.item_number,oi.description,oi.unit
               FROM purchase_order_receipt_items ri
               JOIN purchase_order_items oi ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
               WHERE ri.receipt_id=? ORDER BY ri.id""",
            (receipt_id,),
        ).fetchall()
        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="purchase_order_receipt", entity_id=receipt_id,
            action="purchase_order.receipt_recorded",
            details={
                "order_id": order_id, "receipt_number": payload.receipt_number,
                "warehouse_id": payload.warehouse_id,
                "warehouse_code": warehouse["warehouse_code"],
                "amount_minor": calculated_amount, "order_status": new_status,
                "items": allocated,
            },
        )
        result = {
            "receipt": receipt,
            "items": [dict(row) for row in receipt_items],
            "received_amount_minor": total_received,
            "remaining_amount_minor": order["amount_minor"] - total_received,
            "order_status": new_status,
        }
        _complete_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=f"commercial.purchase-receipt.create:{order_id}",
            key=idempotency_key,
            status_code=201,
            body=result,
        )
        return result


@router.get("/purchase-orders/{order_id}/receipts")
def list_purchase_receipts(
    order_id: int,
    company_id: str,
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        order = db.execute(
            "SELECT id FROM purchase_orders WHERE id=? AND company_id=?",
            (order_id, company_id),
        ).fetchone()
        if order is None:
            raise HTTPException(404, "سفارش خرید یافت نشد")
        rows = db.execute(
            """SELECT r.*,w.warehouse_code,w.name AS warehouse_name,
                      COALESCE((SELECT SUM(x.amount_minor) FROM purchase_order_returns x
                                WHERE x.receipt_id=r.id),0) AS returned_amount_minor
               FROM purchase_order_receipts r
               LEFT JOIN warehouses w ON w.id=r.warehouse_id
               WHERE r.order_id=? ORDER BY r.id""",
            (order_id,),
        ).fetchall()
        result = []
        for row in rows:
            receipt = dict(row)
            receipt["items"] = [
                dict(item) for item in db.execute(
                    """SELECT ri.*,oi.item_number,oi.description,oi.unit,oi.unit_price_minor,
                              COALESCE((
                                  SELECT SUM(rti.quantity_milli)
                                  FROM purchase_order_return_items rti
                                  WHERE rti.receipt_item_id=ri.id
                              ),0) AS returned_quantity_milli
                       FROM purchase_order_receipt_items ri
                       JOIN purchase_order_items oi
                         ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
                       WHERE ri.receipt_id=? ORDER BY ri.id""",
                    (row["id"],),
                ).fetchall()
            ]
            for receipt_item in receipt["items"]:
                receipt_item["remaining_returnable_quantity_milli"] = max(
                    0,
                    receipt_item["quantity_milli"] - receipt_item["returned_quantity_milli"],
                )
            result.append(receipt)
        return result


@router.patch("/purchase-orders/{order_id}/receipts/{receipt_id}/items/{receipt_item_id}/quality")
def update_receipt_item_quality(
    order_id: int,
    receipt_id: int,
    receipt_item_id: int,
    payload: ReceiptQualityUpdate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Record inspection disposition before receipt stock becomes available."""
    status = payload.quality_status
    note = payload.note.strip()
    if status in ("quarantined", "rejected") and not note:
        raise HTTPException(422, "برای قرنطینه یا رد کالا، ثبت علت بازرسی الزامی است")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        operation = "commercial.receipt.quality.update"
        fingerprint = ReceiptQualityIdempotency(
            company_id=payload.company_id,
            order_id=order_id,
            receipt_id=receipt_id,
            receipt_item_id=receipt_item_id,
            quality_status=status,
            note=note,
        )
        replay = _claim_idempotency(
            db, company_id=payload.company_id, actor=actor,
            operation=operation, key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        order = db.execute(
            "SELECT id FROM purchase_orders WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (order_id, payload.company_id),
        ).fetchone()
        if order is None:
            raise HTTPException(404, "سفارش خرید یافت نشد")
        item = db.execute(
            """SELECT ri.id,ri.quality_status,ri.quality_note,ri.quantity_milli,
                      r.receipt_number,r.warehouse_id,oi.item_number,oi.stock_item_id
               FROM purchase_order_receipt_items ri
               JOIN purchase_order_receipts r ON r.id=ri.receipt_id AND r.order_id=ri.order_id
               JOIN purchase_order_items oi ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
               WHERE ri.id=? AND ri.order_id=? AND ri.receipt_id=?""" +
            (" FOR UPDATE OF ri" if is_postgres() else ""),
            (receipt_item_id, order_id, receipt_id),
        ).fetchone()
        if item is None:
            raise HTTPException(404, "قلم رسید در سفارش انتخاب‌شده یافت نشد")
        # Match the database trigger's lock order: receipt item, then warehouse.
        # The transfer path locks the warehouse and only reads receipt items, so
        # this serializes quality disposition without a row/warehouse deadlock.
        if item["warehouse_id"] is not None:
            _lock_inventory_warehouses(db, payload.company_id, [int(item["warehouse_id"])])
        current = item["quality_status"]
        if current == "accepted" and status in ("quarantined", "rejected") and item["stock_item_id"] is not None:
            transferred_out = db.execute(
                """SELECT COALESCE(SUM(ti.quantity_milli),0) AS total
                   FROM stock_transfer_items ti JOIN stock_transfers t
                     ON t.id=ti.transfer_id AND t.company_id=ti.company_id
                   WHERE t.company_id=? AND t.source_warehouse_id=?
                     AND t.status='posted' AND ti.stock_item_id=?""",
                (payload.company_id,item["warehouse_id"],item["stock_item_id"]),
            ).fetchone()["total"]
            if transferred_out:
                raise HTTPException(
                    409,
                    "پس از انتقال موجودی این کالا، تغییر نتیجهٔ تأیید آن به قرنطینه/مردود بدون ردیابی بچ و سریال مجاز نیست",
                )
        allowed = {
            "pending": {"accepted", "quarantined", "rejected"},
            "quarantined": {"accepted", "rejected"},
            "accepted": {"quarantined", "rejected"},
            "rejected": set(),
        }
        if status not in allowed.get(current, set()):
            raise HTTPException(409, "تغییر وضعیت کنترل کیفیت از وضعیت فعلی مجاز نیست")
        inspected_by = actor.get("email") if actor else "anonymous-development"
        db.execute(
            """UPDATE purchase_order_receipt_items
               SET quality_status=?,quality_note=?,quality_inspected_by=?,
                   quality_inspected_at=CURRENT_TIMESTAMP
               WHERE id=? AND order_id=? AND receipt_id=?""",
            (status, note, inspected_by, receipt_item_id, order_id, receipt_id),
        )
        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="purchase_order_receipt_item", entity_id=receipt_item_id,
            action="purchase_order.receipt_item_quality_updated",
            details={
                "order_id": order_id, "receipt_id": receipt_id,
                "receipt_number": item["receipt_number"],
                "item_number": item["item_number"],
                "previous_status": current, "quality_status": status,
                "quantity_milli": item["quantity_milli"], "note": note,
            },
        )
        updated = db.execute(
            """SELECT id,quality_status,quality_note,quality_inspected_by,quality_inspected_at
               FROM purchase_order_receipt_items
               WHERE id=? AND order_id=? AND receipt_id=?""",
            (receipt_item_id, order_id, receipt_id),
        ).fetchone()
        result = dict(updated)
        _complete_idempotency(
            db, company_id=payload.company_id, actor=actor,
            operation=operation, key=idempotency_key,
            status_code=200, body=result,
        )
        return result


@router.post("/purchase-orders/{order_id}/receipts/{receipt_id}/returns", status_code=201)
def record_purchase_return(
    order_id: int,
    receipt_id: int,
    payload: PurchaseReturnCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=16, max_length=128),
):
    """Record returns against delivered order items with per-receipt quantity limits."""
    receipt_item_ids = [item.receipt_item_id for item in payload.items]
    if not _unique_ints(receipt_item_ids):
        raise HTTPException(422, "قلم تحویل‌شده در یک مرجوعی نباید تکرار شود")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        replay = _claim_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=f"commercial.supplier-return.create:{order_id}:{receipt_id}",
            key=idempotency_key,
            payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        order = db.execute(
            "SELECT id FROM purchase_orders WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (order_id, payload.company_id),
        ).fetchone()
        if order is None:
            raise HTTPException(404, "سفارش خرید یافت نشد")

        receipt = db.execute(
            """SELECT r.*
               FROM purchase_order_receipts r
               WHERE r.id=? AND r.order_id=?""",
            (receipt_id, order_id),
        ).fetchone()
        if receipt is None:
            raise HTTPException(404, "رسید متعلق به سفارش موردنظر یافت نشد")
        placeholders = ",".join("?" for _ in receipt_item_ids)
        receipt_items = db.execute(
            f"""SELECT ri.*,oi.item_number,oi.description,oi.unit,oi.unit_price_minor,
                       oi.stock_item_id,oi.stock_item_unit_id,
                       COALESCE(iu.to_base_numerator,1) AS to_base_numerator,
                       COALESCE(iu.to_base_denominator,1) AS to_base_denominator
                FROM purchase_order_receipt_items ri
                JOIN purchase_order_items oi
                  ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
                LEFT JOIN stock_item_units iu ON iu.id=oi.stock_item_unit_id
                     AND iu.company_id=oi.company_id AND iu.stock_item_id=oi.stock_item_id
                WHERE ri.order_id=? AND ri.receipt_id=? AND ri.id IN ({placeholders})""" +
            (" FOR UPDATE OF ri" if is_postgres() else ""),
            [order_id, receipt_id, *receipt_item_ids],
        ).fetchall()
        by_id = {row["id"]: row for row in receipt_items}
        if len(by_id) != len(receipt_item_ids):
            raise HTTPException(404, "یک یا چند قلم به این رسید تعلق ندارد")
        # Match quality reclassification and database-trigger lock order:
        # receipt-item row first, then its warehouse row.
        if receipt["warehouse_id"] is not None:
            _lock_inventory_warehouses(db, payload.company_id, [int(receipt["warehouse_id"])])

        allocated: list[dict] = []
        calculated_amount = 0
        accepted_return_base_by_item: dict[int, int] = {}
        for request_item in payload.items:
            receipt_item = by_id[request_item.receipt_item_id]
            if receipt_item["quality_status"] not in ("accepted", "rejected"):
                raise HTTPException(
                    409,
                    "مرجوعی تأمین‌کننده فقط پس از تعیین تکلیف کنترل کیفیت (تأیید یا رد) مجاز است",
                )
            already_returned = db.execute(
                """SELECT COALESCE(SUM(quantity_milli),0) AS total
                   FROM purchase_order_return_items WHERE receipt_item_id=?""",
                (request_item.receipt_item_id,),
            ).fetchone()["total"]
            if already_returned + request_item.quantity_milli > receipt_item["quantity_milli"]:
                raise HTTPException(
                    409,
                    f"مقدار مرجوعی قلم {receipt_item['item_number']} از مقدار تحویل‌شده بیشتر است",
                )
            if receipt_item["quality_status"] == "accepted" and receipt_item["stock_item_id"] is not None:
                stock_item_id = int(receipt_item["stock_item_id"])
                numerator = int(receipt_item["to_base_numerator"])
                denominator = int(receipt_item["to_base_denominator"])
                base_quantity = (request_item.quantity_milli * numerator + denominator // 2) // denominator
                accepted_return_base_by_item[stock_item_id] = (
                    accepted_return_base_by_item.get(stock_item_id, 0) + base_quantity
                )
            line_amount = _line_total_minor(
                request_item.quantity_milli, receipt_item["unit_price_minor"]
            )
            calculated_amount += line_amount
            allocated.append({
                "receipt_item_id": request_item.receipt_item_id,
                "quantity_milli": request_item.quantity_milli,
                "amount_minor": line_amount,
            })

        if accepted_return_base_by_item:
            source_balances = {
                int(row["stock_item_id"]): int(row["on_hand_quantity_milli"] or 0)
                for row in _warehouse_inventory_rows(db, payload.company_id, int(receipt["warehouse_id"]))
                if row["stock_item_id"] is not None
            }
            for stock_item_id, return_quantity in accepted_return_base_by_item.items():
                if return_quantity > source_balances.get(stock_item_id, 0):
                    raise HTTPException(
                        409,
                        "مقدار مرجوعی از موجودی تأییدشدهٔ باقی‌مانده در انبار رسید بیشتر است؛ ابتدا موجودی منتقل‌شده را به این انبار بازگردانید",
                    )

        if calculated_amount <= 0:
            raise HTTPException(422, "مبلغ مرجوعی باید بزرگ‌تر از صفر باشد")
        if calculated_amount != payload.amount_minor:
            raise HTTPException(
                422,
                "مبلغ مرجوعی باید با جمع مبلغ اقلام مرجوعی برابر باشد",
            )

        returned = db.execute(
            "SELECT COALESCE(SUM(amount_minor),0) AS total FROM purchase_order_returns WHERE receipt_id=?",
            (receipt_id,),
        ).fetchone()["total"]
        if returned + calculated_amount > receipt["amount_minor"]:
            raise HTTPException(409, "مبلغ مرجوعی از مانده قابل مرجوعی این رسید بیشتر است")

        try:
            cur = db.execute(
                """INSERT INTO purchase_order_returns(
                       order_id,receipt_id,return_number,amount_minor,reason
                   ) VALUES(?,?,?,?,?)""",
                (order_id, receipt_id, payload.return_number, calculated_amount, payload.reason),
            )
        except Exception as exc:
            _unique_error(exc, "شماره مرجوعی برای این رسید تکراری است")

        return_id = cur.lastrowid
        for item in allocated:
            db.execute(
                """INSERT INTO purchase_order_return_items(
                       order_id,return_id,receipt_item_id,quantity_milli,amount_minor
                   ) VALUES(?,?,?,?,?)""",
                (
                    order_id, return_id, item["receipt_item_id"],
                    item["quantity_milli"], item["amount_minor"],
                ),
            )

        total_returned = returned + calculated_amount
        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="purchase_order_return", entity_id=return_id,
            action="purchase_order.return_recorded",
            details={
                "order_id": order_id, "receipt_id": receipt_id,
                "return_number": payload.return_number,
                "amount_minor": calculated_amount, "items": allocated,
            },
        )
        result = {
            "return": dict(db.execute(
                "SELECT * FROM purchase_order_returns WHERE id=?", (return_id,)
            ).fetchone()),
            "items": [
                dict(row) for row in db.execute(
                    """SELECT rti.*,oi.item_number,oi.description,oi.unit
                       FROM purchase_order_return_items rti
                       JOIN purchase_order_receipt_items ri
                         ON ri.id=rti.receipt_item_id AND ri.order_id=rti.order_id
                       JOIN purchase_order_items oi
                         ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
                       WHERE rti.return_id=? ORDER BY rti.id""",
                    (return_id,),
                ).fetchall()
            ],
            "returned_amount_minor": total_returned,
            "remaining_returnable_minor": receipt["amount_minor"] - total_returned,
        }
        _complete_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=f"commercial.supplier-return.create:{order_id}:{receipt_id}",
            key=idempotency_key,
            status_code=201,
            body=result,
        )
        return result


@router.get("/purchase-orders/{order_id}/returns")
def list_purchase_returns(
    order_id: int,
    company_id: str,
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        order = db.execute(
            "SELECT id FROM purchase_orders WHERE id=? AND company_id=?",
            (order_id, company_id),
        ).fetchone()
        if order is None:
            raise HTTPException(404, "سفارش خرید یافت نشد")
        rows = db.execute(
            """SELECT x.*,r.receipt_number
               FROM purchase_order_returns x
               JOIN purchase_order_receipts r ON r.id=x.receipt_id
               WHERE x.order_id=? ORDER BY x.id""",
            (order_id,),
        ).fetchall()
        result = []
        for row in rows:
            returned = dict(row)
            returned["items"] = [
                dict(item) for item in db.execute(
                    """SELECT rti.*,oi.item_number,oi.description,oi.unit
                       FROM purchase_order_return_items rti
                       JOIN purchase_order_receipt_items ri
                         ON ri.id=rti.receipt_item_id AND ri.order_id=rti.order_id
                       JOIN purchase_order_items oi
                         ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
                       WHERE rti.return_id=? ORDER BY rti.id""",
                    (row["id"],),
                ).fetchall()
            ]
            result.append(returned)
        return result


@router.get("/purchase-orders")
def list_purchase_orders(
    response: Response,
    company_id: str,
    limit: int = Query(default=250, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        total = db.execute(
            "SELECT COUNT(*) AS total FROM purchase_orders WHERE company_id=?", (company_id,)
        ).fetchone()["total"]
        rows = db.execute(
            """SELECT p.*,r.contract_id,c.contract_number,c.title AS contract_title,
                      COALESCE((SELECT SUM(receipt.amount_minor) FROM purchase_order_receipts receipt
                                WHERE receipt.order_id=p.id),0) AS received_amount_minor,
                      COALESCE((SELECT SUM(x.amount_minor)
                                FROM purchase_order_returns x
                                JOIN purchase_order_receipts r ON r.id=x.receipt_id
                                WHERE r.order_id=p.id),0) AS returned_amount_minor,
                      s.name AS supplier_name
               FROM purchase_orders p
               JOIN suppliers s ON s.id=p.supplier_id
               LEFT JOIN rfqs r ON r.id=p.rfq_id AND r.company_id=p.company_id
               LEFT JOIN contracts c ON c.id=r.contract_id AND c.company_id=r.company_id
               WHERE p.company_id=?
               ORDER BY p.id DESC LIMIT ? OFFSET ?""",
            (company_id, limit, offset),
        ).fetchall()
        _set_catalog_page_headers(response, total, limit, offset, len(rows))
        result = []
        for row in rows:
            item = dict(row)
            item["outstanding_amount_minor"] = max(
                0, item["amount_minor"] - item["received_amount_minor"]
            )
            result.append(item)
        return result

@router.get("/contracts/{contract_id}/procurement-trace")
def get_contract_procurement_trace(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    """Return the in-product RFQ/PO chain linked to one company's contract dossier."""
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        contract = db.execute(
            "SELECT id FROM contracts WHERE id=? AND company_id=?",
            (contract_id, company_id),
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "پرونده قرارداد در شرکت انتخاب‌شده یافت نشد")

        rfq_rows = db.execute(
            """SELECT r.id,r.rfq_number,r.title,r.response_due_date,r.status,r.created_at,
                      (SELECT COUNT(*) FROM rfq_invitations i WHERE i.rfq_id=r.id)
                          AS invited_supplier_count,
                      (SELECT COUNT(*) FROM quotations q
                       WHERE q.rfq_id=r.id AND q.status='submitted')
                          AS quotation_count
               FROM rfqs r
               WHERE r.company_id=? AND r.contract_id=?
               ORDER BY r.created_at DESC,r.id DESC""",
            (company_id, contract_id),
        ).fetchall()

        order_rows = db.execute(
            """SELECT p.id,p.po_number,p.rfq_id,r.rfq_number,
                      s.name AS supplier_name,p.status,p.amount_minor,p.currency,p.created_at,
                      COALESCE((
                          SELECT SUM(receipt.amount_minor)
                          FROM purchase_order_receipts receipt
                          WHERE receipt.order_id=p.id
                      ),0) AS received_amount_minor,
                      COALESCE((
                          SELECT SUM(ret.amount_minor)
                          FROM purchase_order_returns ret
                          JOIN purchase_order_receipts receipt ON receipt.id=ret.receipt_id
                          WHERE receipt.order_id=p.id
                      ),0) AS returned_amount_minor
               FROM purchase_orders p
               JOIN rfqs r
                 ON r.id=p.rfq_id AND r.company_id=p.company_id
               JOIN suppliers s
                 ON s.id=p.supplier_id AND s.company_id=p.company_id
               WHERE p.company_id=? AND r.contract_id=?
               ORDER BY p.created_at DESC,p.id DESC""",
            (company_id, contract_id),
        ).fetchall()

        purchase_orders = []
        for row in order_rows:
            item = dict(row)
            item["net_received_amount_minor"] = max(
                0, int(item["received_amount_minor"]) - int(item["returned_amount_minor"])
            )
            item["remaining_amount_minor"] = max(
                0, int(item["amount_minor"]) - item["net_received_amount_minor"]
            )
            purchase_orders.append(item)

        return {
            "contract_id": contract_id,
            "rfq_count": len(rfq_rows),
            "purchase_order_count": len(purchase_orders),
            "rfqs": [dict(row) for row in rfq_rows],
            "purchase_orders": purchase_orders,
        }

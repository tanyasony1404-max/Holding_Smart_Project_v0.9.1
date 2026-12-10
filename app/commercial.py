"""Commercial affairs services with company membership and role enforcement.

Authentication is required when HOLDING_SMART_ENV=production or
HOLDING_SMART_AUTH_REQUIRED=true. Development mode remains intentionally open
for local sample data only.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Literal

from .database import connect, is_postgres
from .auth import authorize_company, current_actor_optional
from .audit import write_audit

router = APIRouter(prefix="/api/commercial", tags=["commercial-affairs"])


def initialize_commercial() -> None:
    if is_postgres():
        return
    with connect() as db:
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
        # Forward-compatible SQLite schema adjustments for existing local databases.
        rfq_columns = {row["name"] for row in db.execute("PRAGMA table_info(rfqs)")}
        if "response_due_date" not in rfq_columns:
            db.execute("ALTER TABLE rfqs ADD COLUMN response_due_date TEXT")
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


class SupplierCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    supplier_code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=240)
    national_id: str = Field(default="", max_length=80)
    contact_name: str = Field(default="", max_length=160)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)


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


class RfqCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    rfq_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=10000)
    response_due_date: date | None = None
    supplier_ids: list[int] = Field(min_length=1)


class QuotationCreate(BaseModel):
    supplier_id: int
    amount_minor: int = Field(ge=0)
    currency: str = Field(default="IRR", min_length=3, max_length=3)
    delivery_days: int = Field(ge=0)
    notes: str = Field(default="", max_length=4000)


class PurchaseOrderCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    po_number: str = Field(min_length=1, max_length=100)
    quotation_id: int


class PurchaseOrderItemCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    item_number: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    quantity_milli: int = Field(gt=0)
    unit: str = Field(min_length=1, max_length=40)
    unit_price_minor: int = Field(ge=0)


def _line_total_minor(quantity_milli: int, unit_price_minor: int) -> int:
    # Quantity is stored as thousandths; round minor currency units half-up.
    return (quantity_milli * unit_price_minor + 500) // 1000


def _unique_error(exc: Exception, message: str):
    if "UNIQUE constraint failed" in str(exc):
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
def create_supplier(payload: SupplierCreate, actor: dict | None = Depends(current_actor_optional)):
    try:
        with connect() as db:
            authorize_company(db, actor, payload.company_id, "specialist")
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
            return dict(db.execute("SELECT * FROM suppliers WHERE id=?", (cur.lastrowid,)).fetchone())
    except Exception as exc:
        _unique_error(exc, "کد تأمین‌کننده در این شرکت تکراری است")


@router.patch("/suppliers/{supplier_id}")
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    actor: dict | None = Depends(current_actor_optional),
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
            return dict(supplier)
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
        return dict(updated)


@router.get("/suppliers")
def list_suppliers(company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        rows = db.execute(
            "SELECT * FROM suppliers WHERE company_id=? ORDER BY name", (company_id,)
        ).fetchall()
        return [dict(row) for row in rows]


@router.post("/rfqs", status_code=201)
def create_rfq(payload: RfqCreate, actor: dict | None = Depends(current_actor_optional)):
    if payload.response_due_date and payload.response_due_date < date.today():
        raise HTTPException(422, "مهلت دریافت پیشنهاد نمی‌تواند در گذشته باشد")
    if len(set(payload.supplier_ids)) != len(payload.supplier_ids):
        raise HTTPException(422, "تأمین‌کننده تکراری در فهرست دعوت وجود دارد")
    with connect() as db:
        authorize_company(db, actor, payload.company_id, "specialist")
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
                       company_id,rfq_number,title,description,response_due_date
                   ) VALUES(?,?,?,?,?)""",
                (payload.company_id,payload.rfq_number,payload.title,payload.description,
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
                             "response_due_date": payload.response_due_date.isoformat()
                                 if payload.response_due_date else None,
                             "invited_supplier_count": len(payload.supplier_ids)})
        return _decorate_rfq(
            db.execute("SELECT * FROM rfqs WHERE id=?", (rfq_id,)).fetchone()
        )


@router.post("/rfqs/{rfq_id}/quotations", status_code=201)
def submit_quotation(
    rfq_id: int,
    payload: QuotationCreate,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        rfq = db.execute(
            "SELECT * FROM rfqs WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (rfq_id, company_id),
        ).fetchone()
        if rfq is None:
            raise HTTPException(404, "استعلام یافت نشد")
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
        return dict(db.execute("SELECT * FROM quotations WHERE id=?", (cur.lastrowid,)).fetchone())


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
def list_rfqs(company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        rows = db.execute(
            """SELECT r.*,
                      (SELECT COUNT(*) FROM rfq_invitations i WHERE i.rfq_id=r.id)
                          AS invited_supplier_count,
                      (SELECT COUNT(*) FROM quotations q WHERE q.rfq_id=r.id
                       AND q.status='submitted') AS quotation_count
               FROM rfqs r
               WHERE r.company_id=?
               ORDER BY r.created_at DESC,r.id DESC""",
            (company_id,),
        ).fetchall()
        return [_decorate_rfq(row) for row in rows]


@router.post("/rfqs/{rfq_id}/close")
def close_rfq(rfq_id: int, company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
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
        return {"id": rfq_id, "status": "closed"}


@router.post("/rfqs/{rfq_id}/cancel")
def cancel_rfq(rfq_id: int, company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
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
        return {"id": rfq_id, "status": "cancelled"}


@router.post("/purchase-orders", status_code=201)
def create_purchase_order(payload: PurchaseOrderCreate, actor: dict | None = Depends(current_actor_optional)):
    """Award one RFQ quotation and create its draft purchase order atomically."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "manager")
        quotation = db.execute(
            """SELECT q.*,r.company_id,r.status AS rfq_status,s.status AS supplier_status
               FROM quotations q JOIN rfqs r ON r.id=q.rfq_id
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
        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="rfq", entity_id=quotation["rfq_id"],
            action="rfq.awarded",
            details={
                "quotation_id": payload.quotation_id,
                "supplier_id": quotation["supplier_id"],
                "purchase_order_id": cur.lastrowid,
            },
        )
        write_audit(db, company_id=payload.company_id, actor=actor,
                    entity_type="purchase_order", entity_id=cur.lastrowid,
                    action="purchase_order.created",
                    details={"po_number": payload.po_number,
                             "quotation_id": payload.quotation_id,
                             "amount_minor": quotation["amount_minor"],
                             "currency": quotation["currency"]})
        return dict(db.execute("SELECT * FROM purchase_orders WHERE id=?", (cur.lastrowid,)).fetchone())


@router.post("/purchase-orders/{order_id}/items", status_code=201)
def add_purchase_order_item(
    order_id: int,
    payload: PurchaseOrderItemCreate,
    actor: dict | None = Depends(current_actor_optional),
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
        if order["status"] != "draft":
            raise HTTPException(409, "اقلام فقط پیش از صدور سفارش قابل افزودن هستند")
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
                       order_id,item_number,description,quantity_milli,unit,
                       unit_price_minor,line_total_minor
                   ) VALUES(?,?,?,?,?,?,?)""",
                (
                    order_id, payload.item_number, payload.description,
                    payload.quantity_milli, payload.unit,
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
                "unit": payload.unit, "line_total_minor": line_total,
            },
        )
        return dict(
            db.execute("SELECT * FROM purchase_order_items WHERE id=?", (cur.lastrowid,)).fetchone()
        )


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
def issue_purchase_order(order_id: int, company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "manager")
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
        return {"id": order_id, "status": "issued"}



class WarehouseCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    warehouse_code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=240)
    location: str = Field(default="", max_length=500)
    is_default: bool = False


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


class PurchaseReturnItemCreate(BaseModel):
    receipt_item_id: int = Field(gt=0)
    quantity_milli: int = Field(gt=0)


class PurchaseReturnCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    return_number: str = Field(min_length=1, max_length=100)
    amount_minor: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=4000)
    items: list[PurchaseReturnItemCreate] = Field(min_length=1)


@router.post("/warehouses", status_code=201)
def create_warehouse(payload: WarehouseCreate, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "manager")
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


@router.get("/inventory")
def list_inventory(
    company_id: str,
    warehouse_id: int | None = Query(default=None, gt=0),
    actor: dict | None = Depends(current_actor_optional),
):
    """Net stock by warehouse and purchase-order item, after supplier returns."""
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        parameters: list[object] = [company_id]
        warehouse_filter = ""
        if warehouse_id is not None:
            warehouse_filter = " AND w.id=?"
            parameters.append(warehouse_id)
        rows = db.execute(
            f"""SELECT w.id AS warehouse_id,w.warehouse_code,w.name AS warehouse_name,
                       oi.id AS order_item_id,oi.item_number,oi.description,oi.unit,
                       SUM(ri.quantity_milli) AS received_quantity_milli,
                       SUM(COALESCE(ret.returned_quantity_milli,0)) AS returned_quantity_milli,
                       SUM(ri.quantity_milli-COALESCE(ret.returned_quantity_milli,0))
                           AS on_hand_quantity_milli
                FROM warehouses w
                JOIN purchase_orders p ON p.company_id=w.company_id
                JOIN purchase_order_receipts r ON r.order_id=p.id AND r.warehouse_id=w.id
                JOIN purchase_order_receipt_items ri ON ri.order_id=p.id AND ri.receipt_id=r.id
                JOIN purchase_order_items oi ON oi.order_id=p.id AND oi.id=ri.order_item_id
                LEFT JOIN (
                    SELECT receipt_item_id,SUM(quantity_milli) AS returned_quantity_milli
                    FROM purchase_order_return_items GROUP BY receipt_item_id
                ) ret ON ret.receipt_item_id=ri.id
                WHERE w.company_id=?{warehouse_filter}
                GROUP BY w.id,w.warehouse_code,w.name,oi.id,oi.item_number,oi.description,oi.unit
                ORDER BY w.warehouse_code,oi.item_number,oi.id""",
            parameters,
        ).fetchall()
        return [dict(row) for row in rows]


def _unique_ints(values: list[int]) -> bool:
    return len(set(values)) == len(values)


@router.post("/purchase-orders/{order_id}/receipts", status_code=201)
def record_purchase_receipt(
    order_id: int,
    payload: PurchaseReceiptCreate,
    actor: dict | None = Depends(current_actor_optional),
):
    """Record a receipt allocated to order items; both value and quantity limits apply."""
    item_ids = [item.order_item_id for item in payload.items]
    if not _unique_ints(item_ids):
        raise HTTPException(422, "قلم سفارش در یک رسید نباید تکرار شود")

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
                       order_id,receipt_id,order_item_id,quantity_milli,amount_minor
                   ) VALUES(?,?,?,?,?)""",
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
        return {
            "receipt": receipt,
            "items": [dict(row) for row in receipt_items],
            "received_amount_minor": total_received,
            "remaining_amount_minor": order["amount_minor"] - total_received,
            "order_status": new_status,
        }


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


@router.post("/purchase-orders/{order_id}/receipts/{receipt_id}/returns", status_code=201)
def record_purchase_return(
    order_id: int,
    receipt_id: int,
    payload: PurchaseReturnCreate,
    actor: dict | None = Depends(current_actor_optional),
):
    """Record returns against delivered order items with per-receipt quantity limits."""
    receipt_item_ids = [item.receipt_item_id for item in payload.items]
    if not _unique_ints(receipt_item_ids):
        raise HTTPException(422, "قلم تحویل‌شده در یک مرجوعی نباید تکرار شود")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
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
            f"""SELECT ri.*,oi.item_number,oi.description,oi.unit,oi.unit_price_minor
                FROM purchase_order_receipt_items ri
                JOIN purchase_order_items oi
                  ON oi.id=ri.order_item_id AND oi.order_id=ri.order_id
                WHERE ri.order_id=? AND ri.receipt_id=? AND ri.id IN ({placeholders})""",
            [order_id, receipt_id, *receipt_item_ids],
        ).fetchall()
        by_id = {row["id"]: row for row in receipt_items}
        if len(by_id) != len(receipt_item_ids):
            raise HTTPException(404, "یک یا چند قلم به این رسید تعلق ندارد")

        allocated: list[dict] = []
        calculated_amount = 0
        for request_item in payload.items:
            receipt_item = by_id[request_item.receipt_item_id]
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
            line_amount = _line_total_minor(
                request_item.quantity_milli, receipt_item["unit_price_minor"]
            )
            calculated_amount += line_amount
            allocated.append({
                "receipt_item_id": request_item.receipt_item_id,
                "quantity_milli": request_item.quantity_milli,
                "amount_minor": line_amount,
            })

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
        return {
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
def list_purchase_orders(company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        rows = db.execute(
            """SELECT p.*,
                      COALESCE((SELECT SUM(r.amount_minor) FROM purchase_order_receipts r
                                WHERE r.order_id=p.id),0) AS received_amount_minor,
                      COALESCE((SELECT SUM(x.amount_minor)
                                FROM purchase_order_returns x
                                JOIN purchase_order_receipts r ON r.id=x.receipt_id
                                WHERE r.order_id=p.id),0) AS returned_amount_minor,
                      s.name AS supplier_name
               FROM purchase_orders p
               JOIN suppliers s ON s.id=p.supplier_id
               WHERE p.company_id=?
               ORDER BY p.id DESC""",
            (company_id,),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["outstanding_amount_minor"] = max(
                0, item["amount_minor"] - item["received_amount_minor"]
            )
            result.append(item)
        return result

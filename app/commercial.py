"""Commercial affairs vertical slice: suppliers, RFQs, quotations and purchase orders.

Development-only: company_id and actor identifiers are not yet authenticated.
Do not use with sensitive or production data until RBAC and tenant enforcement
are implemented server-side.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .database import connect

router = APIRouter(prefix="/api/commercial", tags=["commercial-affairs"])


def initialize_commercial() -> None:
    with connect() as db:
        db.executescript("""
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
        """)


class SupplierCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    supplier_code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=240)
    national_id: str = Field(default="", max_length=80)
    contact_name: str = Field(default="", max_length=160)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)


class RfqCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    rfq_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=10000)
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


def _unique_error(exc: Exception, message: str):
    if "UNIQUE constraint failed" in str(exc):
        raise HTTPException(409, message) from exc
    raise exc


@router.post("/suppliers", status_code=201)
def create_supplier(payload: SupplierCreate):
    try:
        with connect() as db:
            cur = db.execute(
                """INSERT INTO suppliers(company_id,supplier_code,name,national_id,contact_name,email,phone)
                   VALUES(?,?,?,?,?,?,?)""",
                (payload.company_id,payload.supplier_code,payload.name,payload.national_id,
                 payload.contact_name,payload.email,payload.phone),
            )
            return dict(db.execute("SELECT * FROM suppliers WHERE id=?", (cur.lastrowid,)).fetchone())
    except Exception as exc:
        _unique_error(exc, "کد تأمین‌کننده در این شرکت تکراری است")


@router.get("/suppliers")
def list_suppliers(company_id: str):
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM suppliers WHERE company_id=? ORDER BY name", (company_id,)
        ).fetchall()
        return [dict(row) for row in rows]


@router.post("/rfqs", status_code=201)
def create_rfq(payload: RfqCreate):
    if len(set(payload.supplier_ids)) != len(payload.supplier_ids):
        raise HTTPException(422, "تأمین‌کننده تکراری در فهرست دعوت وجود دارد")
    with connect() as db:
        placeholders = ",".join("?" for _ in payload.supplier_ids)
        suppliers = db.execute(
            f"SELECT id FROM suppliers WHERE company_id=? AND status='active' AND id IN ({placeholders})",
            [payload.company_id, *payload.supplier_ids],
        ).fetchall()
        if len(suppliers) != len(payload.supplier_ids):
            raise HTTPException(422, "همه تأمین‌کنندگان فعال و متعلق به شرکت نیستند")
        try:
            cur = db.execute(
                "INSERT INTO rfqs(company_id,rfq_number,title,description) VALUES(?,?,?,?)",
                (payload.company_id,payload.rfq_number,payload.title,payload.description),
            )
        except Exception as exc:
            _unique_error(exc, "شماره استعلام در این شرکت تکراری است")
        rfq_id = cur.lastrowid
        db.executemany(
            "INSERT INTO rfq_invitations(rfq_id,supplier_id) VALUES(?,?)",
            [(rfq_id, supplier_id) for supplier_id in payload.supplier_ids],
        )
        return dict(db.execute("SELECT * FROM rfqs WHERE id=?", (rfq_id,)).fetchone())


@router.post("/rfqs/{rfq_id}/quotations", status_code=201)
def submit_quotation(rfq_id: int, payload: QuotationCreate):
    with connect() as db:
        rfq = db.execute("SELECT * FROM rfqs WHERE id=?", (rfq_id,)).fetchone()
        if rfq is None:
            raise HTTPException(404, "استعلام یافت نشد")
        if rfq["status"] != "open":
            raise HTTPException(409, "ثبت پیشنهاد برای استعلام بسته مجاز نیست")
        invitation = db.execute(
            "SELECT 1 FROM rfq_invitations WHERE rfq_id=? AND supplier_id=?",
            (rfq_id, payload.supplier_id),
        ).fetchone()
        if invitation is None:
            raise HTTPException(403, "تأمین‌کننده برای این استعلام دعوت نشده است")
        try:
            cur = db.execute(
                """INSERT INTO quotations(rfq_id,supplier_id,amount_minor,currency,delivery_days,notes)
                   VALUES(?,?,?,?,?,?)""",
                (rfq_id,payload.supplier_id,payload.amount_minor,payload.currency,
                 payload.delivery_days,payload.notes),
            )
        except Exception as exc:
            _unique_error(exc, "این تأمین‌کننده قبلاً برای استعلام پیشنهاد ثبت کرده است")
        return dict(db.execute("SELECT * FROM quotations WHERE id=?", (cur.lastrowid,)).fetchone())


@router.get("/rfqs/{rfq_id}/comparison")
def compare_quotations(rfq_id: int, company_id: str):
    with connect() as db:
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


@router.post("/purchase-orders", status_code=201)
def create_purchase_order(payload: PurchaseOrderCreate):
    with connect() as db:
        quotation = db.execute(
            """SELECT q.*,r.company_id,r.status AS rfq_status
               FROM quotations q JOIN rfqs r ON r.id=q.rfq_id WHERE q.id=?""",
            (payload.quotation_id,),
        ).fetchone()
        if quotation is None or quotation["company_id"] != payload.company_id:
            raise HTTPException(404, "پیشنهاد معتبر در شرکت موردنظر یافت نشد")
        if quotation["rfq_status"] != "open":
            raise HTTPException(409, "استعلام باز نیست و سفارش از آن قابل ایجاد نیست")
        try:
            cur = db.execute(
                """INSERT INTO purchase_orders(company_id,po_number,rfq_id,supplier_id,quotation_id,amount_minor,currency)
                   VALUES(?,?,?,?,?,?,?)""",
                (payload.company_id,payload.po_number,quotation["rfq_id"],quotation["supplier_id"],
                 quotation["id"],quotation["amount_minor"],quotation["currency"]),
            )
        except Exception as exc:
            _unique_error(exc, "شماره سفارش خرید در این شرکت تکراری است")
        return dict(db.execute("SELECT * FROM purchase_orders WHERE id=?", (cur.lastrowid,)).fetchone())


@router.post("/purchase-orders/{order_id}/issue")
def issue_purchase_order(order_id: int, company_id: str):
    with connect() as db:
        order = db.execute(
            "SELECT * FROM purchase_orders WHERE id=? AND company_id=?", (order_id,company_id)
        ).fetchone()
        if order is None:
            raise HTTPException(404, "سفارش خرید یافت نشد")
        if order["status"] != "draft":
            raise HTTPException(409, "فقط سفارش پیش‌نویس قابل صدور است")
        db.execute("UPDATE purchase_orders SET status='issued' WHERE id=?", (order_id,))
        return {"id": order_id, "status": "issued"}

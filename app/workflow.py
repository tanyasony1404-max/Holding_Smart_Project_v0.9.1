"""Contract templates, immutable version snapshots and staged approval workflow.

When authentication is enabled, company membership and role checks are applied
server-side and the approver identity is derived from the authenticated session.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from .database import connect, is_postgres
from .auth import authorize_company, current_actor_optional
from .audit import write_audit
from .schemas import ContractMetadata

router = APIRouter(prefix="/api", tags=["templates-and-approvals"])
APPROVAL_STAGES = ("legal", "finance", "executive")


def initialize_workflow() -> None:
    if is_postgres():
        return
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS contract_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            body TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'عمومی',
            is_official INTEGER NOT NULL DEFAULT 0 CHECK(is_official IN (0,1)),
            active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, code)
        );
        CREATE TABLE IF NOT EXISTS contract_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contract_id INTEGER NOT NULL REFERENCES contracts(id),
            version_number INTEGER NOT NULL CHECK(version_number > 0),
            title_snapshot TEXT NOT NULL,
            body_snapshot TEXT NOT NULL DEFAULT '',
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(contract_id, version_number)
        );
        CREATE TABLE IF NOT EXISTS contract_approvals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contract_id INTEGER NOT NULL REFERENCES contracts(id),
            version_number INTEGER NOT NULL,
            stage TEXT NOT NULL CHECK(stage IN ('legal','finance','executive')),
            approver_id TEXT NOT NULL,
            decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
            comment TEXT NOT NULL DEFAULT '',
            decided_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(contract_id, version_number, stage)
        );
        CREATE TRIGGER IF NOT EXISTS prevent_version_after_archive
        BEFORE INSERT ON contract_versions
        WHEN (SELECT status FROM contracts WHERE id=NEW.contract_id) = 'archived'
        BEGIN
            SELECT RAISE(ABORT, 'archived contracts cannot receive new versions');
        END;
        """)
        template_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(contract_templates)")
        }
        if "category" not in template_columns:
            db.execute(
                "ALTER TABLE contract_templates ADD COLUMN category TEXT NOT NULL DEFAULT 'عمومی'"
            )
        db.execute(
            "CREATE INDEX IF NOT EXISTS ix_contract_templates_company_category_active "
            "ON contract_templates(company_id, category, active, name)"
        )


class TemplateCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    category: str = Field(default="عمومی", min_length=1, max_length=80)
    is_official: bool = False

    @field_validator("category")
    @classmethod
    def normalize_category(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("دسته‌بندی الگو نمی‌تواند خالی باشد")
        return normalized


class ContractFromTemplate(ContractMetadata):
    company_id: str = Field(min_length=1, max_length=80)
    contract_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    created_by: str = Field(min_length=1, max_length=120)


class VersionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1)
    created_by: str = Field(min_length=1, max_length=120)


class ApprovalDecision(BaseModel):
    stage: str
    approver_id: str = Field(min_length=1, max_length=120)
    decision: str
    comment: str = Field(default="", max_length=4000)


@router.post("/templates", status_code=201)
def create_template(payload: TemplateCreate, actor: dict | None = Depends(current_actor_optional)):
    try:
        with connect() as db:
            authorize_company(db, actor, payload.company_id, "specialist")
            cur = db.execute(
                """INSERT INTO contract_templates(company_id,code,name,body,category,is_official)
                   VALUES(?,?,?,?,?,?)""",
                (payload.company_id, payload.code, payload.name, payload.body,
                 payload.category, int(payload.is_official)),
            )
            row = db.execute("SELECT * FROM contract_templates WHERE id=?", (cur.lastrowid,)).fetchone()
            write_audit(db, company_id=payload.company_id, actor=actor,
                        entity_type="contract_template", entity_id=cur.lastrowid,
                        action="template.created",
                        details={"code": payload.code, "category": payload.category,
                                 "is_official": payload.is_official})
            return dict(row)
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc):
            raise HTTPException(409, "کد الگو در این شرکت تکراری است") from exc
        raise


@router.get("/templates")
def list_templates(
    company_id: str,
    category: str | None = Query(default=None, min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        if category is None:
            rows = db.execute(
                "SELECT * FROM contract_templates WHERE company_id=? AND active=1 "
                "ORDER BY category, name",
                (company_id,),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT * FROM contract_templates WHERE company_id=? AND category=? AND active=1 "
                "ORDER BY name",
                (company_id, category.strip()),
            ).fetchall()
        return [dict(row) for row in rows]


@router.post("/templates/{template_id}/contracts", status_code=201)
def create_from_template(template_id: int, payload: ContractFromTemplate, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, payload.company_id, "specialist")
        template = db.execute(
            "SELECT * FROM contract_templates WHERE id=? AND company_id=? AND active=1",
            (template_id, payload.company_id),
        ).fetchone()
        if template is None:
            raise HTTPException(404, "الگوی فعال در شرکت موردنظر یافت نشد")
        try:
            cur = db.execute(
                """INSERT INTO contracts(
                       company_id, contract_number, title, contract_type,
                       counterparty_name, counterparty_registration_no,
                       responsible_person, amount_minor, currency,
                       start_date, end_date, notes
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    payload.company_id, payload.contract_number, payload.title,
                    *payload.sql_values(),
                ),
            )
            contract_id = cur.lastrowid
            db.execute(
                """INSERT INTO contract_versions(contract_id,version_number,title_snapshot,body_snapshot,created_by)
                   VALUES(?,?,?,?,?)""",
                (contract_id, 1, payload.title, template["body"], actor["email"] if actor else payload.created_by),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(409, "شماره قرارداد در این شرکت تکراری است") from exc
            raise
        write_audit(db, company_id=payload.company_id, actor=actor,
                    entity_type="contract", entity_id=contract_id,
                    action="contract.created_from_template", version_number=1,
                    details={"contract_number": payload.contract_number, "template_id": template_id})
        return dict(db.execute("SELECT * FROM contracts WHERE id=?", (contract_id,)).fetchone())


@router.get("/contracts/{contract_id}/versions")
def list_versions(contract_id: int, company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        contract = db.execute(
            "SELECT id FROM contracts WHERE id=? AND company_id=?", (contract_id, company_id)
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد یافت نشد")
        rows = db.execute(
            "SELECT * FROM contract_versions WHERE contract_id=? ORDER BY version_number DESC",
            (contract_id,),
        ).fetchall()
        return [dict(row) for row in rows]


@router.post("/contracts/{contract_id}/versions", status_code=201)
def add_version(
    contract_id: int,
    payload: VersionCreate,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        row = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (contract_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد یافت نشد")
        if row["status"] == "archived":
            raise HTTPException(409, "قرارداد بایگانی‌شده قابل ویرایش نیست")
        number = row["current_version"] + 1
        db.execute(
            "INSERT INTO contract_versions(contract_id,version_number,title_snapshot,body_snapshot,created_by) VALUES(?,?,?,?,?)",
            (contract_id, number, payload.title, payload.body, actor["email"] if actor else payload.created_by),
        )
        db.execute(
            "UPDATE contracts SET title=?,current_version=?,approved_version=NULL,status='draft' WHERE id=?",
            (payload.title, number, contract_id),
        )
        write_audit(db, company_id=row["company_id"], actor=actor,
                    entity_type="contract", entity_id=contract_id,
                    action="contract.version_created", version_number=number,
                    details={"title": payload.title})
        return dict(db.execute("SELECT * FROM contract_versions WHERE contract_id=? AND version_number=?",
                               (contract_id, number)).fetchone())


@router.post("/contracts/{contract_id}/submit")
def submit_for_approval(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        row = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (contract_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد یافت نشد")
        if row["status"] != "draft":
            raise HTTPException(409, "فقط پیش‌نویس قابل ارسال برای تأیید است")
        rejected = db.execute(
            "SELECT 1 FROM contract_approvals WHERE contract_id=? AND version_number=? AND decision='rejected'",
            (contract_id, row["current_version"]),
        ).fetchone()
        if rejected:
            raise HTTPException(409, "پس از رد قرارداد، برای ارسال مجدد باید نسخه جدید ایجاد شود")
        db.execute("UPDATE contracts SET status='review' WHERE id=?", (contract_id,))
        write_audit(db, company_id=row["company_id"], actor=actor,
                    entity_type="contract", entity_id=contract_id,
                    action="contract.submitted", version_number=row["current_version"],
                    details={"status": "review"})
        return {"contract_id": contract_id, "version": row["current_version"],
                "required_stages": list(APPROVAL_STAGES), "status": "review"}


@router.post("/contracts/{contract_id}/approvals")
def record_approval(
    contract_id: int,
    payload: ApprovalDecision,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    if payload.stage not in APPROVAL_STAGES or payload.decision not in ("approved", "rejected"):
        raise HTTPException(422, "مرحله یا تصمیم تأیید نامعتبر است")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        required_role = "senior_manager" if payload.stage == "executive" else "manager"
        authorize_company(db, actor, company_id, required_role)
        row = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (contract_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد یافت نشد")
        if row["status"] != "review":
            raise HTTPException(409, "قرارداد در وضعیت بررسی نیست")
        version = row["current_version"]
        version_row = db.execute(
            "SELECT created_by FROM contract_versions WHERE contract_id=? AND version_number=?",
            (contract_id, version),
        ).fetchone()
        prior = db.execute(
            "SELECT stage,decision,approver_id FROM contract_approvals WHERE contract_id=? AND version_number=?",
            (contract_id, version),
        ).fetchall()
        decisions = {item["stage"]: item["decision"] for item in prior}
        if actor is not None:
            if version_row and version_row["created_by"].strip().lower() == actor["email"].strip().lower():
                raise HTTPException(403, "ایجادکننده نسخه مجاز به تأیید همان نسخه نیست")
            if any(item["approver_id"].strip().lower() == actor["email"].strip().lower() for item in prior):
                raise HTTPException(409, "هر مرحله تأیید باید توسط کاربر مجزایی انجام شود")
        expected = next((stage for stage in APPROVAL_STAGES if stage not in decisions), None)
        if payload.stage != expected:
            raise HTTPException(409, f"مرحله بعدی مورد انتظار: {expected}")
        db.execute(
            """INSERT INTO contract_approvals(contract_id,version_number,stage,approver_id,decision,comment)
               VALUES(?,?,?,?,?,?)""",
            (contract_id, version, payload.stage, actor["email"] if actor else payload.approver_id, payload.decision, payload.comment),
        )
        write_audit(db, company_id=row["company_id"], actor=actor,
                    entity_type="contract", entity_id=contract_id,
                    action="contract.approval_recorded", version_number=version,
                    details={"stage": payload.stage, "decision": payload.decision})
        if payload.decision == "rejected":
            db.execute("UPDATE contracts SET status='draft',approved_version=NULL WHERE id=?", (contract_id,))
            return {"status": "draft", "decision": "rejected", "stage": payload.stage}
        decisions[payload.stage] = "approved"
        if all(decisions.get(stage) == "approved" for stage in APPROVAL_STAGES):
            db.execute(
                "UPDATE contracts SET status='approved',approved_version=? WHERE id=?",
                (version, contract_id),
            )
            return {"status": "approved", "approved_version": version}
        return {"status": "review", "approved_stage": payload.stage,
                "next_stage": APPROVAL_STAGES[len(decisions)]}


@router.get("/contracts/{contract_id}/approvals")
def list_approvals(contract_id: int, company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        contract = db.execute(
            "SELECT id FROM contracts WHERE id=? AND company_id=?", (contract_id, company_id)
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد یافت نشد")
        rows = db.execute(
            "SELECT * FROM contract_approvals WHERE contract_id=? ORDER BY version_number, id",
            (contract_id,),
        ).fetchall()
        return [dict(row) for row in rows]

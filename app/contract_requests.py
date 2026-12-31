"""Company-scoped TPL-001 contract request intake and first-line review."""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from .auth import authorize_company, current_actor_optional
from .audit import write_audit_fail_closed as write_audit
from .database import connect, is_postgres
from .idempotency import _claim_idempotency, _complete_idempotency
from .schemas import ContractType, serialize_contract_metadata

router = APIRouter(prefix="/api/contract-requests", tags=["contract-requests"])

RequestStatus = Literal["submitted", "under_review", "approved", "rejected"]
RequestPriority = Literal["normal", "high", "urgent"]
ConflictDisclosure = Literal["not_declared", "none", "declared"]


def initialize_contract_requests() -> None:
    if is_postgres():
        return
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS contract_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_number TEXT,
            contract_id INTEGER REFERENCES contracts(id),
            company_id TEXT NOT NULL,
            department TEXT NOT NULL DEFAULT '',
            requester_name TEXT NOT NULL,
            contract_type TEXT NOT NULL DEFAULT 'other'
                CHECK(contract_type IN ('service','goods_purchase','construction','nda','amendment','other')),
            subject TEXT NOT NULL,
            justification TEXT NOT NULL,
            proposed_counterparty_name TEXT NOT NULL DEFAULT '',
            budget_reference TEXT NOT NULL DEFAULT '',
            amount_minor INTEGER CHECK(amount_minor IS NULL OR amount_minor >= 0),
            currency TEXT NOT NULL DEFAULT 'IRR',
            needed_by TEXT,
            priority TEXT NOT NULL DEFAULT 'normal'
                CHECK(priority IN ('normal','high','urgent')),
            conflict_of_interest TEXT NOT NULL DEFAULT 'not_declared'
                CHECK(conflict_of_interest IN ('not_declared','none','declared')),
            conflict_details TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'submitted'
                CHECK(status IN ('submitted','under_review','approved','rejected')),
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            review_started_by TEXT,
            review_started_at TEXT,
            decided_by TEXT,
            decided_at TEXT,
            decision_comment TEXT NOT NULL DEFAULT '',
            UNIQUE(company_id, request_number)
        );
        CREATE INDEX IF NOT EXISTS ix_contract_requests_company_status
            ON contract_requests(company_id, status, id DESC);
        CREATE INDEX IF NOT EXISTS ix_contract_requests_company_type
            ON contract_requests(company_id, contract_type, id DESC);
        CREATE INDEX IF NOT EXISTS ix_contract_requests_company_needed_by
            ON contract_requests(company_id, needed_by);
        """)
        request_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(contract_requests)")
        }
        if "contract_id" not in request_columns:
            db.execute(
                "ALTER TABLE contract_requests ADD COLUMN contract_id INTEGER REFERENCES contracts(id)"
            )
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_contract_requests_company_contract "
            "ON contract_requests(company_id,contract_id) WHERE contract_id IS NOT NULL"
        )


class ContractRequestCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    department: str = Field(default="", max_length=160)
    requester_name: str = Field(min_length=1, max_length=160)
    contract_type: ContractType = "other"
    subject: str = Field(min_length=1, max_length=300)
    justification: str = Field(min_length=1, max_length=5000)
    proposed_counterparty_name: str = Field(default="", max_length=240)
    budget_reference: str = Field(default="", max_length=120)
    amount_minor: int | None = Field(default=None, ge=0)
    currency: str = Field(default="IRR", min_length=3, max_length=3)
    needed_by: date | None = None
    priority: RequestPriority = "normal"
    conflict_of_interest: ConflictDisclosure = "not_declared"
    conflict_details: str = Field(default="", max_length=2000)

    @field_validator(
        "department", "requester_name", "subject", "justification",
        "proposed_counterparty_name", "budget_reference", "conflict_details",
    )
    @classmethod
    def trim_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        result = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", result):
            raise ValueError("واحد پول باید یک کد سه‌حرفی لاتین باشد")
        return result

    @model_validator(mode="after")
    def validate_request_integrity(self):
        required_text = {
            "requester_name": self.requester_name,
            "subject": self.subject,
            "justification": self.justification,
        }
        empty_fields = [field for field, value in required_text.items() if not value]
        if empty_fields:
            raise ValueError(
                "نام درخواست‌کننده، موضوع و شرح ضرورت پس از حذف فاصله‌ها نباید خالی باشند"
            )
        if self.conflict_of_interest == "declared" and not self.conflict_details:
            raise ValueError("در صورت اعلام تعارض منافع، توضیح آن الزامی است")
        return self


class ContractRequestDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str = Field(default="", max_length=4000)

    @field_validator("comment")
    @classmethod
    def trim_comment(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_rejection_reason(self):
        if self.decision == "rejected" and not self.comment:
            raise ValueError("برای رد درخواست، درج علت الزامی است")
        return self


class ContractRequestStartReviewIdempotency(BaseModel):
    request_id: int = Field(gt=0)
    company_id: str = Field(min_length=1, max_length=80)


class ContractRequestDecisionIdempotency(BaseModel):
    request_id: int = Field(gt=0)
    company_id: str = Field(min_length=1, max_length=80)
    decision: Literal["approved", "rejected"]
    comment: str = Field(default="", max_length=4000)


class ContractRequestOut(ContractRequestCreate):
    id: int
    request_number: str
    status: RequestStatus
    created_by: str
    created_at: datetime
    review_started_by: str | None = None
    review_started_at: datetime | None = None
    decided_by: str | None = None
    decided_at: datetime | None = None
    decision_comment: str = ""
    contract_id: int | None = None


class ContractRequestConvert(BaseModel):
    template_id: int = Field(gt=0)
    contract_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)

    @field_validator("contract_number", "title")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("شماره و عنوان قرارداد نمی‌توانند خالی باشند")
        return normalized


class ContractRequestConversionIdempotency(BaseModel):
    """Fingerprint the tenant, source request and full conversion decision."""
    request_id: int = Field(gt=0)
    company_id: str = Field(min_length=1, max_length=80)
    template_id: int = Field(gt=0)
    contract_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)


def _request_by_id(db, request_id: int, company_id: str, *, lock: bool = False):
    return db.execute(
        "SELECT * FROM contract_requests WHERE id=? AND company_id=?" +
        (" FOR UPDATE" if lock and is_postgres() else ""),
        (request_id, company_id),
    ).fetchone()


@router.post("", status_code=201, response_model=ContractRequestOut)
def create_contract_request(
    payload: ContractRequestCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Create one contract request and safely replay uncertain client retries."""
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        operation = "contracts.request.create"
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
        created_by = actor["email"] if actor else "anonymous-development"
        cursor = db.execute(
            """INSERT INTO contract_requests(
                   company_id,department,requester_name,contract_type,subject,
                   justification,proposed_counterparty_name,budget_reference,
                   amount_minor,currency,needed_by,priority,conflict_of_interest,
                   conflict_details,created_by
               ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                payload.company_id, payload.department, payload.requester_name,
                payload.contract_type, payload.subject, payload.justification,
                payload.proposed_counterparty_name, payload.budget_reference,
                payload.amount_minor,
                payload.currency,
                payload.needed_by.isoformat() if payload.needed_by else None,
                payload.priority, payload.conflict_of_interest,
                payload.conflict_details, created_by,
            ),
        )
        request_id = int(cursor.lastrowid)
        request_number = f"CR-{datetime.now(timezone.utc).year}-{request_id:08d}"
        db.execute(
            "UPDATE contract_requests SET request_number=? WHERE id=?",
            (request_number, request_id),
        )
        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="contract_request", entity_id=request_id,
            action="contract_request.submitted",
            details={
                "request_number": request_number,
                "contract_type": payload.contract_type,
                "priority": payload.priority,
            },
        )
        result = dict(db.execute(
            "SELECT * FROM contract_requests WHERE id=?", (request_id,)
        ).fetchone())
        replay_body = ContractRequestOut.model_validate(result).model_dump(mode="json")
        _complete_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            status_code=201,
            body=replay_body,
        )
        return result


@router.get("", response_model=list[ContractRequestOut])
def list_contract_requests(
    company_id: str = Query(min_length=1, max_length=80),
    status: RequestStatus | None = None,
    contract_type: ContractType | None = None,
    q: str | None = Query(default=None, max_length=120),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        filters = ["company_id=?"]
        parameters: list[str] = [company_id]
        if status:
            filters.append("status=?")
            parameters.append(status)
        if contract_type:
            filters.append("contract_type=?")
            parameters.append(contract_type)
        if q and q.strip():
            pattern = "%" + q.strip().lower() + "%"
            filters.append(
                "(LOWER(COALESCE(request_number,'')) LIKE ? "
                "OR LOWER(subject) LIKE ? OR LOWER(requester_name) LIKE ? "
                "OR LOWER(proposed_counterparty_name) LIKE ?)"
            )
            parameters.extend([pattern, pattern, pattern, pattern])
        rows = db.execute(
            "SELECT * FROM contract_requests WHERE " + " AND ".join(filters) +
            " ORDER BY id DESC",
            parameters,
        ).fetchall()
        return [dict(row) for row in rows]


@router.post("/{request_id}/start-review", response_model=ContractRequestOut)
def start_contract_request_review(
    request_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        row = _request_by_id(db, request_id, company_id, lock=True)
        if row is None:
            raise HTTPException(404, "درخواست قرارداد یافت نشد")
        operation = "contracts.request.start_review"
        fingerprint = ContractRequestStartReviewIdempotency(
            request_id=request_id, company_id=company_id
        )
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code, content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        if row["status"] != "submitted":
            raise HTTPException(409, "فقط درخواست ثبت‌شده قابل شروع بررسی است")
        reviewer = actor["email"] if actor else "anonymous-development"
        db.execute(
            """UPDATE contract_requests SET status='under_review',
                   review_started_by=?, review_started_at=CURRENT_TIMESTAMP
               WHERE id=? AND company_id=?""",
            (reviewer, request_id, company_id),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_request", entity_id=request_id,
            action="contract_request.review_started",
            details={"request_number": row["request_number"]},
        )
        result = ContractRequestOut.model_validate(dict(db.execute(
            "SELECT * FROM contract_requests WHERE id=? AND company_id=?",
            (request_id, company_id),
        ).fetchone())).model_dump(mode="json")
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=200, body=result,
        )
        return result


@router.post("/{request_id}/decision", response_model=ContractRequestOut)
def decide_contract_request(
    request_id: int,
    payload: ContractRequestDecision,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        row = _request_by_id(db, request_id, company_id, lock=True)
        if row is None:
            raise HTTPException(404, "درخواست قرارداد یافت نشد")
        operation = "contracts.request.decision"
        fingerprint = ContractRequestDecisionIdempotency(
            request_id=request_id, company_id=company_id,
            decision=payload.decision, comment=payload.comment,
        )
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code, content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        if row["status"] != "under_review":
            raise HTTPException(409, "تصمیم فقط پس از شروع بررسی ثبت می‌شود")
        reviewer = actor["email"] if actor else "anonymous-development"
        db.execute(
            """UPDATE contract_requests SET status=?, decided_by=?,
                   decided_at=CURRENT_TIMESTAMP, decision_comment=?
               WHERE id=? AND company_id=?""",
            (payload.decision, reviewer, payload.comment, request_id, company_id),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_request", entity_id=request_id,
            action="contract_request." + payload.decision,
            details={
                "request_number": row["request_number"],
                "decision": payload.decision,
            },
        )
        result = ContractRequestOut.model_validate(dict(db.execute(
            "SELECT * FROM contract_requests WHERE id=? AND company_id=?",
            (request_id, company_id),
        ).fetchone())).model_dump(mode="json")
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=200, body=result,
        )
        return result


@router.post("/{request_id}/create-contract", status_code=201)
def create_contract_from_approved_request(
    request_id: int,
    payload: ContractRequestConvert,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Create one draft contract and safely replay a committed conversion."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        request_row = _request_by_id(db, request_id, company_id, lock=True)
        if request_row is None:
            raise HTTPException(404, "درخواست قرارداد یافت نشد")
        operation = "contracts.request.convert"
        fingerprint_payload = ContractRequestConversionIdempotency(
            request_id=request_id,
            company_id=company_id,
            template_id=payload.template_id,
            contract_number=payload.contract_number,
            title=payload.title,
        )
        replay = _claim_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            payload=fingerprint_payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        if request_row["status"] != "approved":
            raise HTTPException(409, "تهیه پیش‌نویس فقط برای درخواست تأییدشده مجاز است")
        if request_row["contract_id"] is not None:
            raise HTTPException(409, "برای این درخواست قبلاً پیش‌نویس قرارداد ایجاد شده است")

        template = db.execute(
            "SELECT * FROM contract_templates WHERE id=? AND company_id=? AND active=1"
            + (" FOR UPDATE" if is_postgres() else ""),
            (payload.template_id, company_id),
        ).fetchone()
        if template is None:
            raise HTTPException(404, "الگوی فعال متعلق به شرکت درخواست یافت نشد")
        if template["scope"] == "personal":
            if (
                actor is None
                or template["owner_user_id"] is None
                or int(actor["user_id"]) != int(template["owner_user_id"])
            ):
                raise HTTPException(404, "الگوی شخصی متعلق به کاربر درخواست‌کننده یافت نشد")
        if template["published_version"] is None:
            raise HTTPException(409, "پیش‌نویس فقط از نسخه منتشرشده الگو قابل تهیه است")
        template_version = db.execute(
            """SELECT * FROM contract_template_versions
               WHERE company_id=? AND template_id=? AND version_number=?
                 AND status='PUBLISHED'""",
            (company_id, payload.template_id, template["published_version"]),
        ).fetchone()
        if template_version is None:
            raise HTTPException(409, "نسخه منتشرشده الگو در دسترس نیست")

        request_notes = [
            f"درخواست مرتبط: {request_row['request_number']}",
            f"شناسه درخواست: {request_row['id']}",
            f"واحد درخواست‌کننده: {request_row['department'] or 'اعلام نشده'}",
            f"مرجع بودجه: {request_row['budget_reference'] or 'اعلام نشده'}",
            f"اولویت درخواست: {request_row['priority']}",
            f"وضعیت تعارض منافع: {request_row['conflict_of_interest']}",
        ]
        if request_row["decision_comment"]:
            request_notes.append(f"توضیح تأیید اولیه: {request_row['decision_comment']}")
        if request_row["needed_by"]:
            request_notes.append(f"تاریخ موردنیاز اعلام‌شده: {request_row['needed_by']}")
        notes = "\n".join(request_notes)[:4000]
        created_by = actor["email"] if actor else request_row["created_by"]

        try:
            cursor = db.execute(
                """INSERT INTO contracts(
                       company_id,contract_number,title,contract_type,
                       counterparty_name,counterparty_registration_no,
                       responsible_person,amount_minor,currency,start_date,end_date,notes,
                       source_template_id,source_template_version
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    company_id, payload.contract_number, payload.title,
                    request_row["contract_type"],
                    request_row["proposed_counterparty_name"],
                    "", request_row["requester_name"],
                    request_row["amount_minor"], request_row["currency"],
                    None, None, notes, payload.template_id, template["published_version"],
                ),
            )
            contract_id = int(cursor.lastrowid)
            db.execute(
                """INSERT INTO contract_versions(
                       contract_id,version_number,title_snapshot,body_snapshot,
                       metadata_snapshot_json,created_by
                   ) VALUES(?,?,?,?,?,?)""",
                (
                    contract_id, 1, payload.title, template_version["body_snapshot"],
                    serialize_contract_metadata({
                        "contract_type": request_row["contract_type"],
                        "counterparty_name": request_row["proposed_counterparty_name"],
                        "counterparty_registration_no": "",
                        "responsible_person": request_row["requester_name"],
                        "amount_minor": request_row["amount_minor"],
                        "currency": request_row["currency"],
                        "start_date": None, "end_date": None, "notes": notes,
                    }),
                    created_by,
                ),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc) or getattr(exc, "sqlstate", None) == "23505":
                raise HTTPException(409, "شماره قرارداد در این شرکت تکراری است") from exc
            raise

        updated = db.execute(
            """UPDATE contract_requests SET contract_id=?
               WHERE id=? AND company_id=? AND contract_id IS NULL""",
            (contract_id, request_id, company_id),
        )
        if updated.rowcount != 1:
            raise HTTPException(409, "درخواست هم‌زمان به قرارداد دیگری متصل شده است")

        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract", entity_id=contract_id,
            action="contract.created_from_request", version_number=1,
            details={
                "request_id": request_id,
                "request_number": request_row["request_number"],
                "contract_number": payload.contract_number,
                "template_id": payload.template_id,
                "template_version": template["published_version"],
            },
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_request", entity_id=request_id,
            action="contract_request.converted_to_contract",
            details={"contract_id": contract_id, "contract_number": payload.contract_number},
        )
        contract = dict(db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?",
            (contract_id, company_id),
        ).fetchone())
        linked_request = dict(db.execute(
            "SELECT * FROM contract_requests WHERE id=? AND company_id=?",
            (request_id, company_id),
        ).fetchone())
        result = {"request": linked_request, "contract": contract}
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

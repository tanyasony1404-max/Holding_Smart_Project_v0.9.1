"""Company-scoped TPL-001 contract request intake and first-line review."""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator

from .auth import authorize_company, current_actor_optional
from .audit import write_audit
from .database import connect, is_postgres
from .schemas import ContractType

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
):
    with connect() as db:
        authorize_company(db, actor, payload.company_id, "specialist")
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
        return dict(db.execute(
            "SELECT * FROM contract_requests WHERE id=?", (request_id,)
        ).fetchone())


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
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        row = _request_by_id(db, request_id, company_id, lock=True)
        if row is None:
            raise HTTPException(404, "درخواست قرارداد یافت نشد")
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
        return dict(db.execute(
            "SELECT * FROM contract_requests WHERE id=?", (request_id,)
        ).fetchone())


@router.post("/{request_id}/decision", response_model=ContractRequestOut)
def decide_contract_request(
    request_id: int,
    payload: ContractRequestDecision,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        row = _request_by_id(db, request_id, company_id, lock=True)
        if row is None:
            raise HTTPException(404, "درخواست قرارداد یافت نشد")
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
        return dict(db.execute(
            "SELECT * FROM contract_requests WHERE id=?", (request_id,)
        ).fetchone())

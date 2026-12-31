"""Company-scoped contract amendment workbench.

An amendment is a new contract record linked to an exact approved parent
version. The parent contract and all of its snapshots remain untouched.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from .auth import authorize_company, current_actor_optional
from .audit import write_audit_fail_closed as write_audit
from .database import connect, is_postgres
from .idempotency import _claim_idempotency, _complete_idempotency
from .schemas import serialize_contract_metadata


router = APIRouter(prefix="/api", tags=["contract-amendments"])

AmendmentType = Literal[
    "supplemental", "modifying", "replacement", "termination", "other"
]


class ContractAmendmentCreate(BaseModel):
    template_id: int = Field(gt=0)
    contract_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    amendment_type: AmendmentType = "modifying"
    reason: str = Field(min_length=1, max_length=2000)
    change_summary: str = Field(min_length=1, max_length=2000)
    before_text: str = Field(min_length=1)
    after_text: str = Field(min_length=1)
    amount_minor: int | None = Field(default=None, ge=0, le=9_223_372_036_854_775_807)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    start_date: date | None = None
    end_date: date | None = None
    created_by: str | None = Field(default=None, max_length=120)

    @field_validator("contract_number", "title", "reason", "change_summary")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("این فیلد الزامی است")
        return normalized

    @field_validator("before_text", "after_text")
    @classmethod
    def preserve_snapshot_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("متن Snapshot نمی‌تواند خالی باشد")
        # Do not normalize legal content: boundary whitespace is part of the exact snapshot.
        return value

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha() or not normalized.isascii():
            raise ValueError("واحد پول باید یک کد سه‌حرفی لاتین باشد")
        return normalized

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("تاریخ پایان نمی‌تواند پیش از تاریخ شروع باشد")
        return self


class ContractAmendmentIdempotency(BaseModel):
    """Bind the request fingerprint to the tenant and exact parent contract."""
    company_id: str = Field(min_length=1, max_length=80)
    parent_contract_id: int = Field(gt=0)
    payload: ContractAmendmentCreate


def initialize_contract_amendments() -> None:
    """Create the local SQLite lineage schema; PostgreSQL uses migration 022."""
    if is_postgres():
        return
    with connect() as db:
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_contracts_company_id "
            "ON contracts(company_id,id)"
        )
        db.executescript("""
        CREATE TABLE IF NOT EXISTS contract_amendments (
            amendment_contract_id INTEGER PRIMARY KEY,
            company_id TEXT NOT NULL,
            parent_contract_id INTEGER NOT NULL,
            parent_version_number INTEGER NOT NULL CHECK(parent_version_number > 0),
            amendment_number INTEGER NOT NULL CHECK(amendment_number > 0),
            amendment_type TEXT NOT NULL
                CHECK(amendment_type IN ('supplemental','modifying','replacement','termination','other')),
            reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 2000),
            change_summary TEXT NOT NULL CHECK(length(trim(change_summary)) BETWEEN 1 AND 2000),
            before_text TEXT NOT NULL CHECK(length(trim(before_text)) > 0),
            after_text TEXT NOT NULL CHECK(length(trim(after_text)) > 0),
            parent_version_sha256 TEXT NOT NULL
                CHECK(length(parent_version_sha256)=64 AND parent_version_sha256 NOT GLOB '*[^0-9a-f]*'),
            created_by TEXT NOT NULL CHECK(length(trim(created_by)) > 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(company_id,amendment_contract_id)
                REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
            FOREIGN KEY(company_id,parent_contract_id)
                REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
            FOREIGN KEY(parent_contract_id,parent_version_number)
                REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT,
            CHECK(amendment_contract_id<>parent_contract_id),
            UNIQUE(company_id,parent_contract_id,amendment_number)
        );
        CREATE INDEX IF NOT EXISTS ix_contract_amendments_company_parent
            ON contract_amendments(company_id,parent_contract_id,amendment_number DESC);
        CREATE INDEX IF NOT EXISTS ix_contract_amendments_company_child
            ON contract_amendments(company_id,amendment_contract_id);

        CREATE TRIGGER IF NOT EXISTS trg_contract_amendments_insert_guard
        BEFORE INSERT ON contract_amendments
        WHEN NOT EXISTS (
            SELECT 1
            FROM contracts p
            JOIN contracts c
              ON c.id=NEW.amendment_contract_id AND c.company_id=NEW.company_id
            JOIN contract_versions cv
              ON cv.contract_id=c.id AND cv.version_number=1
            JOIN contract_versions pv
              ON pv.contract_id=p.id AND pv.version_number=NEW.parent_version_number
            WHERE p.id=NEW.parent_contract_id
              AND p.company_id=NEW.company_id
              AND p.status='approved'
              AND p.approved_version=p.current_version
              AND p.current_version=NEW.parent_version_number
              AND pv.body_snapshot=NEW.before_text
              AND c.contract_type='amendment'
              AND c.status='draft'
              AND c.archive_status='active'
              AND c.current_version=1
              AND cv.body_snapshot=NEW.after_text
              AND length(NEW.parent_version_sha256)=64
              AND NEW.parent_version_sha256 NOT GLOB '*[^0-9a-f]*'
        )
        BEGIN
            SELECT RAISE(ABORT, 'amendment must reference the exact approved parent version and a new draft child');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contract_amendments_no_update
        BEFORE UPDATE ON contract_amendments
        BEGIN
            SELECT RAISE(ABORT, 'contract amendment lineage is immutable');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contract_amendments_no_delete
        BEFORE DELETE ON contract_amendments
        BEGIN
            SELECT RAISE(ABORT, 'contract amendment lineage is immutable');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contract_versions_no_update
        BEFORE UPDATE ON contract_versions
        BEGIN
            SELECT RAISE(ABORT, 'contract version snapshots are immutable; create a new version');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contract_versions_no_delete
        BEFORE DELETE ON contract_versions
        BEGIN
            SELECT RAISE(ABORT, 'contract version snapshots are immutable');
        END;
        """)


def _template_owner_required(template: Any, actor: dict[str, Any] | None) -> None:
    if template["scope"] == "personal":
        if actor is None or template["owner_user_id"] is None:
            raise HTTPException(404, "الگوی شخصی یافت نشد")
        if int(actor["user_id"]) != int(template["owner_user_id"]):
            raise HTTPException(404, "الگوی شخصی یافت نشد")


def _parent_version_fingerprint(parent_id: int, version: Any) -> str:
    snapshot = {
        "contract_id": int(parent_id),
        "version_number": int(version["version_number"]),
        "title_snapshot": str(version["title_snapshot"]),
        "body_snapshot": str(version["body_snapshot"]),
        "created_by": str(version["created_by"]),
        "created_at": str(version["created_at"]),
    }
    canonical = json.dumps(
        snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _amendment_select(*, include_snapshots: bool = True) -> str:
    # Register views must not fetch large legal text blobs for every amendment.
    # The detail endpoint and create response keep the full snapshot projection.
    amendment_columns = "a.*" if include_snapshots else """a.amendment_contract_id,
                     a.company_id,
                     a.parent_contract_id,
                     a.parent_version_number,
                     a.amendment_number,
                     a.amendment_type,
                     a.reason,
                     a.change_summary,
                     a.parent_version_sha256,
                     a.created_by,
                     a.created_at"""
    return f"""SELECT {amendment_columns},
                     p.contract_number AS parent_contract_number,
                     p.title AS parent_contract_title,
                     p.status AS parent_status,
                     p.archive_status AS parent_archive_status,
                     c.contract_number AS amendment_contract_number,
                     c.title AS amendment_title,
                     c.status AS amendment_status,
                     c.archive_status AS amendment_archive_status,
                     c.current_version AS amendment_current_version
              FROM contract_amendments a
              JOIN contracts p
                ON p.id=a.parent_contract_id AND p.company_id=a.company_id
              JOIN contracts c
                ON c.id=a.amendment_contract_id AND c.company_id=a.company_id"""


@router.post("/contracts/{parent_contract_id}/amendments", status_code=201)
def create_contract_amendment(
    parent_contract_id: int,
    payload: ContractAmendmentCreate,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    if not company_id.strip():
        raise HTTPException(422, "شناسه شرکت الزامی است")

    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")

        # Claim/replay before checking mutable parent state. A client retry after
        # an ambiguous response must recover the committed amendment, not create
        # another child contract or be rejected by later lifecycle transitions.
        operation = "contracts.amendment.create"
        idempotency_payload = ContractAmendmentIdempotency(
            company_id=company_id,
            parent_contract_id=parent_contract_id,
            payload=payload,
        )
        replay = _claim_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            payload=idempotency_payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )

        parent = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?"
            + (" FOR UPDATE" if is_postgres() else ""),
            (parent_contract_id, company_id),
        ).fetchone()
        if parent is None:
            raise HTTPException(404, "قرارداد مادر در شرکت انتخاب‌شده یافت نشد")
        if (
            parent["status"] != "approved"
            or parent["approved_version"] is None
            or int(parent["approved_version"]) != int(parent["current_version"])
        ):
            raise HTTPException(409, "الحاقیه فقط بر پایه نسخه جاری و تأییدشده قرارداد مادر قابل ایجاد است")

        parent_version_number = int(parent["approved_version"])
        parent_version = db.execute(
            """SELECT version_number,title_snapshot,body_snapshot,created_by,created_at
               FROM contract_versions
               WHERE contract_id=? AND version_number=?""",
            (parent_contract_id, parent_version_number),
        ).fetchone()
        if parent_version is None:
            raise HTTPException(409, "Snapshot نسخه تأییدشده قرارداد مادر در دسترس نیست")
        if payload.before_text != str(parent_version["body_snapshot"]):
            raise HTTPException(
                409,
                "متن قبل از تغییر باید دقیقاً با متن نسخه مبنای تأییدشده قرارداد مادر یکسان باشد",
            )

        effective_start = payload.start_date or (
            date.fromisoformat(str(parent["start_date"])) if parent["start_date"] else None
        )
        effective_end = payload.end_date or (
            date.fromisoformat(str(parent["end_date"])) if parent["end_date"] else None
        )
        if effective_start and effective_end and effective_end < effective_start:
            raise HTTPException(
                422,
                "تاریخ پایان مؤثر الحاقیه نمی‌تواند پیش از تاریخ شروع مؤثر آن باشد",
            )

        template = db.execute(
            "SELECT * FROM contract_templates WHERE id=? AND company_id=? AND active=1",
            (payload.template_id, company_id),
        ).fetchone()
        if template is None:
            raise HTTPException(404, "الگوی فعال در شرکت موردنظر یافت نشد")
        _template_owner_required(template, actor)
        if template["published_version"] is None:
            raise HTTPException(409, "برای ایجاد الحاقیه باید نسخه منتشرشده یک الگوی معتبر انتخاب شود")
        template_version_number = int(template["published_version"])
        template_version = db.execute(
            """SELECT * FROM contract_template_versions
               WHERE company_id=? AND template_id=? AND version_number=? AND status='PUBLISHED'""",
            (company_id, payload.template_id, template_version_number),
        ).fetchone()
        if template_version is None:
            raise HTTPException(409, "نسخه منتشرشده الگو در دسترس نیست")

        amendment_number_row = db.execute(
            """SELECT COALESCE(MAX(amendment_number),0)+1 AS next_number
               FROM contract_amendments
               WHERE company_id=? AND parent_contract_id=?""",
            (company_id, parent_contract_id),
        ).fetchone()
        amendment_number = int(amendment_number_row["next_number"])
        created_by = (
            str(actor["email"]) if actor and actor.get("email")
            else (payload.created_by.strip() if payload.created_by else "anonymous-development")
        )

        try:
            child_cursor = db.execute(
                """INSERT INTO contracts(
                       company_id,contract_number,title,contract_type,
                       counterparty_name,counterparty_registration_no,
                       responsible_person,amount_minor,currency,
                       start_date,end_date,notes,source_template_id,source_template_version
                   ) VALUES(?,?,?,'amendment',?,?,?,?,?,?,?,?,?,?)""",
                (
                    company_id,
                    payload.contract_number,
                    payload.title,
                    parent["counterparty_name"],
                    parent["counterparty_registration_no"],
                    parent["responsible_person"],
                    payload.amount_minor if payload.amount_minor is not None else parent["amount_minor"],
                    payload.currency if payload.currency is not None else parent["currency"],
                    payload.start_date.isoformat() if payload.start_date else parent["start_date"],
                    payload.end_date.isoformat() if payload.end_date else parent["end_date"],
                    parent["notes"],
                    payload.template_id,
                    template_version_number,
                ),
            )
            amendment_contract_id = int(child_cursor.lastrowid)
            db.execute(
                """INSERT INTO contract_versions(
                       contract_id,version_number,title_snapshot,body_snapshot,
                       metadata_snapshot_json,created_by
                   ) VALUES(?,1,?,?,?,?)""",
                (
                    amendment_contract_id, payload.title, payload.after_text,
                    serialize_contract_metadata({
                        "contract_type": "amendment",
                        "counterparty_name": parent["counterparty_name"],
                        "counterparty_registration_no": parent["counterparty_registration_no"],
                        "responsible_person": parent["responsible_person"],
                        "amount_minor": payload.amount_minor if payload.amount_minor is not None else parent["amount_minor"],
                        "currency": payload.currency if payload.currency is not None else parent["currency"],
                        "start_date": payload.start_date if payload.start_date is not None else parent["start_date"],
                        "end_date": payload.end_date if payload.end_date is not None else parent["end_date"],
                        "notes": parent["notes"],
                    }),
                    created_by,
                ),
            )
            parent_digest = _parent_version_fingerprint(parent_contract_id, parent_version)
            db.execute(
                """INSERT INTO contract_amendments(
                       amendment_contract_id,company_id,parent_contract_id,parent_version_number,
                       amendment_number,amendment_type,reason,change_summary,before_text,
                       after_text,parent_version_sha256,created_by
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    amendment_contract_id, company_id, parent_contract_id,
                    parent_version_number, amendment_number, payload.amendment_type,
                    payload.reason, payload.change_summary, payload.before_text,
                    payload.after_text, parent_digest, created_by,
                ),
            )
        except Exception as exc:
            message = str(exc)
            if (
                "UNIQUE constraint failed" in message
                or "duplicate key value" in message
                or getattr(exc, "sqlstate", None) == "23505"
            ):
                raise HTTPException(409, "شماره قرارداد یا شماره الحاقیه تکراری است") from exc
            if "FOREIGN KEY constraint failed" in message or getattr(exc, "sqlstate", None) == "23503":
                raise HTTPException(409, "ارتباط نسخه مبنا یا قرارداد مادر معتبر نیست") from exc
            if "contract amendment" in message or "amendment must reference" in message:
                raise HTTPException(409, "شرایط ثبت الحاقیه در پایگاه داده برقرار نیست") from exc
            raise

        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="contract_amendment",
            entity_id=amendment_contract_id,
            action="contract.amendment_created",
            version_number=1,
            details={
                "parent_contract_id": parent_contract_id,
                "parent_contract_number": parent["contract_number"],
                "parent_version_number": parent_version_number,
                "parent_version_sha256": parent_digest,
                "amendment_number": amendment_number,
                "amendment_type": payload.amendment_type,
                "template_id": payload.template_id,
                "template_version": template_version_number,
            },
        )

        row = db.execute(
            _amendment_select() + " WHERE a.company_id=? AND a.amendment_contract_id=?",
            (company_id, amendment_contract_id),
        ).fetchone()
        result = dict(row)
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


@router.get("/contracts/{parent_contract_id}/amendments")
def list_contract_amendments(
    parent_contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        parent = db.execute(
            "SELECT id FROM contracts WHERE id=? AND company_id=?",
            (parent_contract_id, company_id),
        ).fetchone()
        if parent is None:
            raise HTTPException(404, "قرارداد مادر در شرکت انتخاب‌شده یافت نشد")
        rows = db.execute(
            _amendment_select(include_snapshots=False)
            + " WHERE a.company_id=? AND a.parent_contract_id=? ORDER BY a.amendment_number DESC",
            (company_id, parent_contract_id),
        ).fetchall()
        return [dict(row) for row in rows]


@router.get("/contracts/{contract_id}/amendment")
def get_contract_amendment_lineage(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        row = db.execute(
            _amendment_select() + " WHERE a.company_id=? AND a.amendment_contract_id=?",
            (company_id, contract_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "این قرارداد به‌عنوان الحاقیه ثبت نشده است")
        return dict(row)

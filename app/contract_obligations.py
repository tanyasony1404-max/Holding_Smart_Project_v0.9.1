"""Contract obligation and due-date tracking, scoped to the owning company."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Literal, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from .auth import authorize_company, current_actor_optional
from .audit import write_audit_fail_closed as write_audit
from .database import connect, is_postgres
from .idempotency import _claim_idempotency, _complete_idempotency

router = APIRouter(prefix="/api", tags=["contract-obligations"])

OBLIGATION_TYPES = ("delivery", "payment", "report", "insurance", "renewal", "other")
OBLIGATION_STATUSES = ("open", "in_progress", "completed", "waived")
ALLOWED_TRANSITIONS = {
    "open": {"in_progress", "completed", "waived"},
    "in_progress": {"open", "completed", "waived"},
    "completed": set(),
    "waived": set(),
}


def initialize_contract_obligations() -> None:
    """Create the local schema and safely upgrade existing SQLite databases."""
    if is_postgres():
        return
    with connect() as db:
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_contracts_company_id "
            "ON contracts(company_id,id)"
        )
        db.executescript("""
        CREATE TABLE IF NOT EXISTS contract_obligations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            contract_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            obligation_type TEXT NOT NULL DEFAULT 'other'
                CHECK(obligation_type IN ('delivery','payment','report','insurance','renewal','other')),
            description TEXT NOT NULL DEFAULT '',
            responsible_person TEXT NOT NULL DEFAULT '',
            due_date TEXT NOT NULL,
            reminder_date TEXT,
            status TEXT NOT NULL DEFAULT 'open'
                CHECK(status IN ('open','in_progress','completed','waived')),
            resolution_note TEXT NOT NULL DEFAULT '',
            resolved_at TEXT,
            created_by TEXT NOT NULL,
            updated_by TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(company_id,contract_id)
                REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
            CHECK(reminder_date IS NULL OR reminder_date <= due_date)
        );
        CREATE INDEX IF NOT EXISTS ix_contract_obligations_company_due
            ON contract_obligations(company_id,due_date,status,id);
        CREATE INDEX IF NOT EXISTS ix_contract_obligations_contract
            ON contract_obligations(company_id,contract_id,due_date,id);

        CREATE TRIGGER IF NOT EXISTS prevent_contract_obligation_reparent
        BEFORE UPDATE OF company_id,contract_id ON contract_obligations
        WHEN NEW.company_id != OLD.company_id OR NEW.contract_id != OLD.contract_id
        BEGIN
            SELECT RAISE(ABORT, 'contract obligation cannot be moved to another company or contract');
        END;

        CREATE TRIGGER IF NOT EXISTS validate_contract_obligation_status
        BEFORE UPDATE OF status ON contract_obligations
        WHEN OLD.status != NEW.status
         AND NOT (
            (OLD.status='open' AND NEW.status IN ('in_progress','completed','waived'))
            OR (OLD.status='in_progress' AND NEW.status IN ('open','completed','waived'))
         )
        BEGIN
            SELECT RAISE(ABORT, 'invalid contract obligation status transition');
        END;

        CREATE TRIGGER IF NOT EXISTS prevent_contract_obligation_delete
        BEFORE DELETE ON contract_obligations
        BEGIN
            SELECT RAISE(ABORT, 'contract obligation history cannot be deleted');
        END;
        """)


class ContractObligationCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    obligation_type: Literal["delivery", "payment", "report", "insurance", "renewal", "other"] = "other"
    description: str = Field(default="", max_length=4000)
    responsible_person: str = Field(default="", max_length=160)
    due_date: date
    reminder_date: date | None = None

    @field_validator("title")
    @classmethod
    def trim_title(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("عنوان تعهد الزامی است")
        return normalized


class ContractObligationTransition(BaseModel):
    resolution_note: str = Field(default="", max_length=2000)


class ContractObligationCreateIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    contract_id: int = Field(gt=0)
    payload: ContractObligationCreate


class ContractObligationTransitionIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    contract_id: int = Field(gt=0)
    obligation_id: int = Field(gt=0)
    target: Literal["open", "in_progress", "completed", "waived"]
    payload: ContractObligationTransition


class ContractObligationUpdateIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    contract_id: int = Field(gt=0)
    obligation_id: int = Field(gt=0)
    payload: dict[str, Any]


def _date_value(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _decorate_obligation(row: Any) -> dict[str, Any]:
    item = dict(row)
    due = _date_value(item["due_date"])
    reminder_value = item.get("reminder_date")
    reminder = _date_value(reminder_value) if reminder_value else None
    today = date.today()
    item["days_to_due"] = (due - today).days
    if item["status"] in {"completed", "waived"}:
        item["due_state"] = "resolved"
    elif due < today:
        item["due_state"] = "overdue"
    elif due == today:
        item["due_state"] = "due_today"
    elif reminder is not None and reminder <= today:
        item["due_state"] = "reminder_due"
    else:
        item["due_state"] = "upcoming"
    item["action_required"] = item["status"] in {"open", "in_progress"}
    return item


def _contract_for_company(db, contract_id: int, company_id: str, *, lock: bool = False):
    query = "SELECT id,contract_number,title,status FROM contracts WHERE id=? AND company_id=?"
    if lock and is_postgres():
        query += " FOR UPDATE"
    return db.execute(query, (contract_id, company_id)).fetchone()


@router.post("/contracts/{contract_id}/obligations", status_code=201)
def create_contract_obligation(
    contract_id: int,
    payload: ContractObligationCreate,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    if payload.reminder_date and payload.reminder_date > payload.due_date:
        raise HTTPException(422, "تاریخ یادآوری نمی‌تواند بعد از سررسید تعهد باشد")
    with connect() as db:
        # SQLite SELECT statements do not open a write transaction. Reserve the
        # writer before checking active renewals so two requests cannot both pass.
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        _ = authorize_company(db, actor, company_id, "specialist")
        operation = "contracts.obligation.create"
        idempotency_payload = ContractObligationCreateIdempotency(
            company_id=company_id, contract_id=contract_id, payload=payload
        )
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=idempotency_payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        # PostgreSQL locks the parent contract row. Every renewal creation for
        # this contract serializes on that row before checking active follow-ups.
        contract = _contract_for_company(db, contract_id, company_id, lock=True)
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت انتخاب‌شده یافت نشد")
        if payload.obligation_type == "renewal":
            existing_renewal = db.execute(
                """SELECT id FROM contract_obligations
                   WHERE company_id=? AND contract_id=?
                     AND obligation_type='renewal'
                     AND status IN ('open','in_progress')
                   ORDER BY id ASC LIMIT 1""",
                (company_id, contract_id),
            ).fetchone()
            if existing_renewal is not None:
                raise HTTPException(
                    409,
                    "برای این قرارداد یک پیگیری تمدید فعال وجود دارد؛ ابتدا همان تعهد را تکمیل یا تعیین‌تکلیف کنید.",
                )
        created_by = actor["email"] if actor else "local-development"
        try:
            cursor = db.execute(
                """INSERT INTO contract_obligations(
                       company_id,contract_id,title,obligation_type,description,
                       responsible_person,due_date,reminder_date,created_by,updated_by
                   ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    company_id, contract_id, payload.title, payload.obligation_type,
                    payload.description, payload.responsible_person,
                    payload.due_date.isoformat(),
                    payload.reminder_date.isoformat() if payload.reminder_date else None,
                    created_by, created_by,
                ),
            )
        except Exception as exc:
            if "FOREIGN KEY constraint failed" in str(exc) or getattr(exc, "sqlstate", None) == "23503":
                raise HTTPException(404, "قرارداد متعلق به شرکت انتخاب‌شده نیست") from exc
            raise
        obligation_id = cursor.lastrowid
        row = db.execute(
            """SELECT o.*,c.contract_number,c.title AS contract_title
               FROM contract_obligations o
               JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
               WHERE o.id=? AND o.company_id=?""",
            (obligation_id, company_id),
        ).fetchone()
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_obligation", entity_id=obligation_id,
            action="contract_obligation.created",
            details={
                "contract_id": contract_id,
                "contract_number": contract["contract_number"],
                "title": payload.title,
                "obligation_type": payload.obligation_type,
                "due_date": payload.due_date.isoformat(),
                "reminder_date": payload.reminder_date.isoformat() if payload.reminder_date else None,
            },
        )
        result = _decorate_obligation(row)
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=201, body=result,
        )
        return result


@router.get("/contracts/{contract_id}/obligations")
def list_contract_obligations(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    status: Literal["open", "in_progress", "completed", "waived"] | None = None,
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        contract = _contract_for_company(db, contract_id, company_id)
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت انتخاب‌شده یافت نشد")
        filters = ["o.company_id=?", "o.contract_id=?"]
        params: list[Any] = [company_id, contract_id]
        if status:
            filters.append("o.status=?")
            params.append(status)
        rows = db.execute(
            """SELECT o.*,c.contract_number,c.title AS contract_title
               FROM contract_obligations o
               JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
               WHERE """ + " AND ".join(filters) + " ORDER BY o.due_date ASC,o.id ASC",
            params,
        ).fetchall()
        return [_decorate_obligation(row) for row in rows]



@router.get("/contracts/expiry-watch")
def list_contract_expiry_watch(
    company_id: str = Query(min_length=1, max_length=80),
    days_ahead: int = Query(default=90, ge=0, le=730),
    expired_days: int = Query(default=30, ge=0, le=730),
    limit: int = Query(default=200, ge=1, le=500),
    actor: dict | None = Depends(current_actor_optional),
):
    """Show approved active contracts nearing or recently past expiry."""
    today = date.today()
    window_start = today - timedelta(days=expired_days)
    window_end = today + timedelta(days=days_ahead)
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        rows = db.execute(
            """SELECT c.*,
                      (SELECT COUNT(*) FROM contract_obligations o
                       WHERE o.company_id=c.company_id AND o.contract_id=c.id
                         AND o.obligation_type='renewal'
                         AND o.status IN ('open','in_progress')) AS open_renewal_obligation_count,
                      (SELECT MIN(o.due_date) FROM contract_obligations o
                       WHERE o.company_id=c.company_id AND o.contract_id=c.id
                         AND o.obligation_type='renewal'
                         AND o.status IN ('open','in_progress')) AS next_renewal_obligation_date
               FROM contracts c
               WHERE c.company_id=? AND c.status='approved'
                 AND c.approved_version=c.current_version
                 AND c.archive_status='active'
                 AND c.end_date IS NOT NULL
                 AND c.end_date>=? AND c.end_date<=?
               ORDER BY c.end_date ASC,c.id ASC
               LIMIT ?""",
            (
                company_id,
                window_start if is_postgres() else window_start.isoformat(),
                window_end if is_postgres() else window_end.isoformat(),
                limit,
            ),
        ).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            end_date = _date_value(item["end_date"])
            item["days_to_end"] = (end_date - today).days
            item["expiry_state"] = (
                "expired" if end_date < today
                else "ends_today" if end_date == today
                else "ending_soon"
            )
            item["open_renewal_obligation_count"] = int(item["open_renewal_obligation_count"] or 0)
            item["has_open_renewal_obligation"] = item["open_renewal_obligation_count"] > 0
            item["renewal_action_required"] = not item["has_open_renewal_obligation"]
            results.append(item)
        return results


@router.get("/contract-obligations")
def list_company_contract_obligations(
    response: Response,
    company_id: str = Query(min_length=1, max_length=80),
    status: Literal["open", "in_progress", "completed", "waived"] | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
    overdue_only: bool = False,
    reminder_due_only: bool = False,
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    actor: dict | None = Depends(current_actor_optional),
):
    if due_from and due_to and due_from > due_to:
        raise HTTPException(422, "بازه سررسید نامعتبر است")
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        filters = ["o.company_id=?"]
        params: list[Any] = [company_id]
        if status:
            filters.append("o.status=?")
            params.append(status)
        if due_from:
            filters.append("o.due_date>=?")
            params.append(due_from if is_postgres() else due_from.isoformat())
        if due_to:
            filters.append("o.due_date<=?")
            params.append(due_to if is_postgres() else due_to.isoformat())
        today = date.today()
        if overdue_only:
            filters.append("o.due_date<?")
            params.append(today if is_postgres() else today.isoformat())
            filters.append("o.status IN ('open','in_progress')")
        if reminder_due_only:
            filters.append("o.reminder_date IS NOT NULL AND o.reminder_date<=?")
            params.append(today if is_postgres() else today.isoformat())
            filters.append("o.status IN ('open','in_progress')")
        if q and q.strip():
            pattern = "%" + q.strip().lower() + "%"
            filters.append(
                "(LOWER(o.title) LIKE ? OR LOWER(o.responsible_person) LIKE ? "
                "OR LOWER(c.contract_number) LIKE ? OR LOWER(c.title) LIKE ?)"
            )
            params.extend([pattern, pattern, pattern, pattern])
        where_clause = " AND ".join(filters)
        total = int(db.execute(
            """SELECT COUNT(*) AS total
               FROM contract_obligations o
               JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
               WHERE """ + where_clause,
            params,
        ).fetchone()["total"])
        rows = db.execute(
            """SELECT o.*,c.contract_number,c.title AS contract_title
               FROM contract_obligations o
               JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
               WHERE """ + where_clause + " ORDER BY o.due_date ASC,o.id ASC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        response.headers["X-Total-Count"] = str(total)
        response.headers["X-Page-Limit"] = str(limit)
        response.headers["X-Page-Offset"] = str(offset)
        response.headers["X-Has-More"] = "true" if offset + len(rows) < total else "false"
        return [_decorate_obligation(row) for row in rows]


class ContractObligationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    obligation_type: Literal["delivery", "payment", "report", "insurance", "renewal", "other"] | None = None
    description: str | None = Field(default=None, max_length=4000)
    responsible_person: str | None = Field(default=None, max_length=160)
    due_date: date | None = None
    reminder_date: date | None = None

    @field_validator("title")
    @classmethod
    def trim_optional_title(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("عنوان تعهد الزامی است")
        return normalized


@router.patch("/contracts/{contract_id}/obligations/{obligation_id}")
def update_contract_obligation(
    contract_id: int,
    obligation_id: int,
    payload: ContractObligationUpdate,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(422, "حداقل یک فیلد برای ویرایش باید ارسال شود")
    if "due_date" in payload.model_fields_set and payload.due_date is None:
        raise HTTPException(422, "تاریخ سررسید الزامی است")
    for key in ("title", "obligation_type", "description", "responsible_person"):
        if key in updates and updates[key] is None:
            raise HTTPException(422, f"مقدار فیلد {key} نمی‌تواند خالی باشد")

    normalized = {}
    for key, value in updates.items():
        normalized[key] = value.isoformat() if isinstance(value, date) else value

    with connect() as db:
        # SQLite serializes writers before reading the current row. PostgreSQL uses
        # a row lock below, so concurrent edits cannot silently overwrite each other.
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        operation = "contracts.obligation.update"
        idempotency_payload = ContractObligationUpdateIdempotency(
            company_id=company_id,
            contract_id=contract_id,
            obligation_id=obligation_id,
            payload=dict(normalized),
        )
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=idempotency_payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        contract = _contract_for_company(db, contract_id, company_id, lock=True)
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت انتخاب‌شده یافت نشد")
        query = (
            "SELECT * FROM contract_obligations WHERE id=? AND company_id=? AND contract_id=?"
            + (" FOR UPDATE" if is_postgres() else "")
        )
        row = db.execute(query, (obligation_id, company_id, contract_id)).fetchone()
        if row is None:
            raise HTTPException(404, "تعهد قرارداد یافت نشد")
        if row["status"] in {"completed", "waived"}:
            raise HTTPException(409, "تعهد مختومه قابل ویرایش نیست")

        # Changing an active obligation into a renewal must obey the same
        # one-active-renewal rule as creating a new renewal obligation.
        if normalized.get("obligation_type") == "renewal" and row["obligation_type"] != "renewal":
            existing_renewal = db.execute(
                """SELECT id FROM contract_obligations
                   WHERE company_id=? AND contract_id=? AND obligation_type='renewal'
                     AND status IN ('open','in_progress') AND id<>?
                   ORDER BY id ASC LIMIT 1""",
                (company_id, contract_id, obligation_id),
            ).fetchone()
            if existing_renewal is not None:
                raise HTTPException(
                    409,
                    "برای این قرارداد یک پیگیری تمدید فعال وجود دارد؛ ابتدا همان تعهد را تکمیل یا تعیین‌تکلیف کنید.",
                )

        effective_due = normalized.get("due_date", row["due_date"])
        effective_reminder = normalized.get("reminder_date", row["reminder_date"])
        if effective_reminder and _date_value(effective_reminder) > _date_value(effective_due):
            raise HTTPException(422, "تاریخ یادآوری نمی‌تواند بعد از سررسید تعهد باشد")

        changed = {
            key: value for key, value in normalized.items()
            if str(row[key])[:10] != str(value)[:10] if key in {"due_date", "reminder_date"}
        }
        for key, value in normalized.items():
            if key not in {"due_date", "reminder_date"} and row[key] != value:
                changed[key] = value
        if not changed:
            result = db.execute(
                """SELECT o.*,c.contract_number,c.title AS contract_title
                   FROM contract_obligations o
                   JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
                   WHERE o.id=? AND o.company_id=?""",
                (obligation_id, company_id),
            ).fetchone()
            decorated = _decorate_obligation(result)
            _complete_idempotency(
                db, company_id=company_id, actor=actor, operation=operation,
                key=idempotency_key, status_code=200, body=decorated,
            )
            return decorated

        allowed = {"title", "obligation_type", "description", "responsible_person", "due_date", "reminder_date"}
        if not set(changed).issubset(allowed):
            raise HTTPException(422, "فیلد ویرایش‌پذیر نامعتبر است")
        assignments = ", ".join(f"{key}=?" for key in changed)
        values = list(changed.values())
        updated_by = actor["email"] if actor else "local-development"
        db.execute(
            f"UPDATE contract_obligations SET {assignments},updated_by=?,updated_at=CURRENT_TIMESTAMP "
            "WHERE id=? AND company_id=? AND contract_id=?",
            (*values, updated_by, obligation_id, company_id, contract_id),
        )
        updated = db.execute(
            """SELECT o.*,c.contract_number,c.title AS contract_title
               FROM contract_obligations o
               JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
               WHERE o.id=? AND o.company_id=?""",
            (obligation_id, company_id),
        ).fetchone()
        date_changes = {
            key: {
                "before": str(row[key])[:10] if row[key] is not None else None,
                "after": str(changed[key])[:10] if changed[key] is not None else None,
            }
            for key in ("due_date", "reminder_date")
            if key in changed
        }
        audit_details = {
            "changed_fields": sorted(changed),
            "status": row["status"],
        }
        if date_changes:
            audit_details["date_changes"] = date_changes
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_obligation", entity_id=obligation_id,
            action="contract_obligation.updated",
            details=audit_details,
        )
        decorated = _decorate_obligation(updated)
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=200, body=decorated,
        )
        return decorated


@router.post("/contracts/{contract_id}/obligations/{obligation_id}/transition")
def transition_contract_obligation(
    contract_id: int,
    obligation_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    target: Literal["open", "in_progress", "completed", "waived"] = Query(...),
    payload: ContractObligationTransition = ContractObligationTransition(),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    required_role = "manager" if target == "waived" else "specialist"
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, required_role)
        operation = "contracts.obligation.transition"
        idempotency_payload = ContractObligationTransitionIdempotency(
            company_id=company_id, contract_id=contract_id,
            obligation_id=obligation_id, target=target, payload=payload,
        )
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=idempotency_payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        contract = _contract_for_company(db, contract_id, company_id, lock=True)
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت انتخاب‌شده یافت نشد")
        query = (
            "SELECT * FROM contract_obligations WHERE id=? AND company_id=? AND contract_id=?"
            + (" FOR UPDATE" if is_postgres() else "")
        )
        row = db.execute(query, (obligation_id, company_id, contract_id)).fetchone()
        if row is None:
            raise HTTPException(404, "تعهد قرارداد یافت نشد")
        if target not in ALLOWED_TRANSITIONS[row["status"]]:
            raise HTTPException(409, f"تغییر وضعیت تعهد از {row['status']} به {target} مجاز نیست")
        if target in {"completed", "waived"} and not payload.resolution_note.strip():
            raise HTTPException(422, "برای بستن تعهد، درج توضیح نتیجه الزامی است")
        updated_by = actor["email"] if actor else "local-development"
        resolved_at = target in {"completed", "waived"}
        db.execute(
            """UPDATE contract_obligations
               SET status=?,resolution_note=?,resolved_at=CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE NULL END,
                   updated_by=?,updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND company_id=? AND contract_id=?""",
            (
                target, payload.resolution_note.strip(), resolved_at, updated_by,
                obligation_id, company_id, contract_id,
            ),
        )
        updated = db.execute(
            """SELECT o.*,c.contract_number,c.title AS contract_title
               FROM contract_obligations o
               JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
               WHERE o.id=? AND o.company_id=?""",
            (obligation_id, company_id),
        ).fetchone()
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_obligation", entity_id=obligation_id,
            action="contract_obligation.status_changed",
            details={
                "contract_id": contract_id,
                "previous_status": row["status"],
                "new_status": target,
                "resolution_note": payload.resolution_note.strip(),
            },
        )
        result = _decorate_obligation(updated)
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=200, body=result,
        )
        return result

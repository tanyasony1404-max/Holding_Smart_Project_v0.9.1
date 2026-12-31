"""Company-scoped assignment and personal inbox for contract obligations."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .auth import authorize_company, current_actor_optional
from .audit import write_audit_fail_closed as write_audit
from .contract_obligations import _contract_for_company, _decorate_obligation
from .database import connect, is_postgres
from .idempotency import _claim_idempotency, _complete_idempotency

router = APIRouter(prefix="/api", tags=["contract-obligation-assignments"])


def initialize_contract_assignments() -> None:
    """Add the nullable assignee reference to existing SQLite installations."""
    if is_postgres():
        return
    with connect() as db:
        columns = {
            row["name"] for row in db.execute("PRAGMA table_info(contract_obligations)").fetchall()
        }
        if "assigned_user_id" not in columns:
            db.execute(
                "ALTER TABLE contract_obligations ADD COLUMN assigned_user_id "
                "INTEGER REFERENCES auth_users(id) ON DELETE RESTRICT"
            )
        db.execute(
            "CREATE INDEX IF NOT EXISTS ix_contract_obligations_assignee "
            "ON contract_obligations(company_id,assigned_user_id,status,due_date,id)"
        )
        db.executescript("""
        DROP TRIGGER IF EXISTS validate_contract_obligation_assignee;
        CREATE TRIGGER validate_contract_obligation_assignee
        BEFORE INSERT ON contract_obligations
        WHEN NEW.assigned_user_id IS NOT NULL
        BEGIN
            SELECT RAISE(ABORT, 'contract obligation assignee must be an active member of the same company')
            WHERE NOT EXISTS (
                SELECT 1
                FROM auth_users u
                JOIN company_memberships m ON m.user_id=u.id
                WHERE u.id=NEW.assigned_user_id
                  AND u.is_active=1
                  AND m.company_id=NEW.company_id
            );
        END;

        DROP TRIGGER IF EXISTS validate_contract_obligation_assignee_update;
        CREATE TRIGGER validate_contract_obligation_assignee_update
        BEFORE UPDATE OF company_id,assigned_user_id ON contract_obligations
        WHEN NEW.assigned_user_id IS NOT NULL
        BEGIN
            SELECT RAISE(ABORT, 'contract obligation assignee must be an active member of the same company')
            WHERE NOT EXISTS (
                SELECT 1
                FROM auth_users u
                JOIN company_memberships m ON m.user_id=u.id
                WHERE u.id=NEW.assigned_user_id
                  AND u.is_active=1
                  AND m.company_id=NEW.company_id
            );
        END;

        CREATE TRIGGER IF NOT EXISTS guard_assigned_obligations_membership_delete
        BEFORE DELETE ON company_memberships
        BEGIN
            SELECT RAISE(ABORT, 'reassign open contract obligations before removing the last company membership')
            WHERE EXISTS (
                SELECT 1 FROM contract_obligations o
                WHERE o.company_id=OLD.company_id AND o.assigned_user_id=OLD.user_id
                  AND o.status IN ('open','in_progress')
            ) AND NOT EXISTS (
                SELECT 1 FROM company_memberships m
                WHERE m.company_id=OLD.company_id AND m.user_id=OLD.user_id
                  AND m.role<>OLD.role
            );
        END;

        CREATE TRIGGER IF NOT EXISTS guard_assigned_obligations_membership_update
        BEFORE UPDATE OF user_id,company_id ON company_memberships
        WHEN NEW.user_id<>OLD.user_id OR NEW.company_id<>OLD.company_id
        BEGIN
            SELECT RAISE(ABORT, 'reassign open contract obligations before changing the last company membership')
            WHERE EXISTS (
                SELECT 1 FROM contract_obligations o
                WHERE o.company_id=OLD.company_id AND o.assigned_user_id=OLD.user_id
                  AND o.status IN ('open','in_progress')
            ) AND NOT EXISTS (
                SELECT 1 FROM company_memberships m
                WHERE m.company_id=OLD.company_id AND m.user_id=OLD.user_id
                  AND m.role<>OLD.role
            );
        END;

        CREATE TRIGGER IF NOT EXISTS guard_assigned_obligations_user_deactivation
        BEFORE UPDATE OF is_active ON auth_users
        WHEN OLD.is_active=1 AND NEW.is_active=0
        BEGIN
            SELECT RAISE(ABORT, 'reassign open contract obligations before deactivating the account')
            WHERE EXISTS (
                SELECT 1 FROM contract_obligations o
                WHERE o.assigned_user_id=OLD.id AND o.status IN ('open','in_progress')
            );
        END;
        """)


def _assignee_rows(db, company_id: str) -> list[dict[str, Any]]:
    if is_postgres():
        rows = db.execute(
            "SELECT user_id,full_name FROM holding_private.list_contract_obligation_assignees(?)",
            (company_id,),
        ).fetchall()
    else:
        rows = db.execute(
            """SELECT DISTINCT u.id AS user_id,u.full_name
               FROM auth_users u
               JOIN company_memberships m ON m.user_id=u.id
               WHERE m.company_id=? AND u.is_active=1
               ORDER BY lower(u.full_name),u.id""",
            (company_id,),
        ).fetchall()
    return [dict(row) for row in rows]


class ObligationAssigneePayload(BaseModel):
    assigned_user_id: int | None = Field(..., gt=0)


class ObligationAssigneeIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    contract_id: int = Field(gt=0)
    obligation_id: int = Field(gt=0)
    payload: ObligationAssigneePayload


@router.get("/contract-obligations/assignees")
def list_contract_obligation_assignees(
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    """Return only active company members, without exposing email or session data."""
    if actor is None:
        raise HTTPException(401, "برای مشاهده اعضای قابل تخصیص باید وارد سامانه شوید")
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        return _assignee_rows(db, company_id)


@router.get("/contract-obligations/mine")
def list_my_contract_obligations(
    company_id: str = Query(min_length=1, max_length=80),
    limit: int = Query(default=200, ge=1, le=500),
    actor: dict | None = Depends(current_actor_optional),
):
    """List open work assigned to the authenticated user in one company."""
    if actor is None:
        raise HTTPException(401, "برای مشاهده کارهای شخصی باید وارد سامانه شوید")
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        rows = db.execute(
            """SELECT o.*,c.contract_number,c.title AS contract_title
               FROM contract_obligations o
               JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
               WHERE o.company_id=? AND o.assigned_user_id=?
                 AND o.status IN ('open','in_progress')
               ORDER BY o.due_date ASC,o.id ASC LIMIT ?""",
            (company_id, int(actor["user_id"]), limit),
        ).fetchall()
        return [_decorate_obligation(row) for row in rows]


@router.put("/contracts/{contract_id}/obligations/{obligation_id}/assignee")
def assign_contract_obligation(
    contract_id: int,
    obligation_id: int,
    payload: ObligationAssigneePayload,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Assign or unassign an open obligation to an active member of its company."""
    if actor is None:
        raise HTTPException(401, "برای تخصیص مسئول باید وارد سامانه شوید")
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        operation = "contracts.obligation.assign"
        idempotency_payload = ObligationAssigneeIdempotency(
            company_id=company_id, contract_id=contract_id,
            obligation_id=obligation_id, payload=payload,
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
        obligation = db.execute(query, (obligation_id, company_id, contract_id)).fetchone()
        if obligation is None:
            raise HTTPException(404, "تعهد قرارداد یافت نشد")
        if obligation["status"] in {"completed", "waived"}:
            raise HTTPException(409, "تعهد مختومه قابل تخصیص مجدد نیست")

        if payload.assigned_user_id is not None:
            member_ids = {int(item["user_id"]) for item in _assignee_rows(db, company_id)}
            if payload.assigned_user_id not in member_ids:
                raise HTTPException(422, "مسئول انتخاب‌شده عضو فعال شرکت جاری نیست")

        previous_id = obligation["assigned_user_id"]
        if previous_id == payload.assigned_user_id:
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

        updated_by = actor["email"] if actor else "local-development"
        db.execute(
            """UPDATE contract_obligations
               SET assigned_user_id=?,updated_by=?,updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND company_id=? AND contract_id=?""",
            (
                payload.assigned_user_id, updated_by,
                obligation_id, company_id, contract_id,
            ),
        )
        result = db.execute(
            """SELECT o.*,c.contract_number,c.title AS contract_title
               FROM contract_obligations o
               JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
               WHERE o.id=? AND o.company_id=?""",
            (obligation_id, company_id),
        ).fetchone()
        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="contract_obligation",
            entity_id=obligation_id,
            action="contract_obligation.assigned" if payload.assigned_user_id is not None
                   else "contract_obligation.unassigned",
            details={
                "contract_id": contract_id,
                "previous_assigned_user_id": previous_id,
                "assigned_user_id": payload.assigned_user_id,
            },
        )
        decorated = _decorate_obligation(result)
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=200, body=decorated,
        )
        return decorated
"""Append-only application audit trail for contract and commercial mutations."""
from __future__ import annotations

import json
import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from .auth import authorize_company, current_actor_optional
from .database import connect, is_postgres

router = APIRouter(prefix="/api/audit", tags=["audit-trail"])


def initialize_audit() -> None:
    if is_postgres():
        return
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            actor_id TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            action TEXT NOT NULL,
            version_number INTEGER,
            correlation_id TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_audit_company_time
            ON audit_events(company_id, occurred_at DESC, id DESC);
        CREATE INDEX IF NOT EXISTS ix_audit_entity
            ON audit_events(company_id, entity_type, entity_id, id DESC);
        CREATE TRIGGER IF NOT EXISTS prevent_audit_event_update
        BEFORE UPDATE ON audit_events
        BEGIN
            SELECT RAISE(ABORT, 'audit events are append-only');
        END;
        CREATE TRIGGER IF NOT EXISTS prevent_audit_event_delete
        BEFORE DELETE ON audit_events
        BEGIN
            SELECT RAISE(ABORT, 'audit events are append-only');
        END;
        """)


def write_audit(
    db,
    *,
    company_id: str,
    actor: dict[str, Any] | None,
    entity_type: str,
    entity_id: str | int,
    action: str,
    version_number: int | None = None,
    details: dict[str, Any] | None = None,
    correlation_id: str | None = None,
) -> None:
    """Write one event inside the caller's transaction.

    Store identifiers and state changes only; never pass passwords, tokens,
    contract bodies, attachments or other secrets in the details object.
    """
    actor_id = actor["email"] if actor else "anonymous-development"
    db.execute(
        """INSERT INTO audit_events(
               company_id,actor_id,entity_type,entity_id,action,version_number,
               correlation_id,details_json
           ) VALUES(?,?,?,?,?,?,?,?)""",
        (
            company_id,
            actor_id,
            entity_type,
            str(entity_id),
            action,
            version_number,
            correlation_id or secrets.token_hex(16),
            json.dumps(details or {}, ensure_ascii=False, sort_keys=True),
        ),
    )


@router.get("")
def list_audit_events(
    company_id: str = Query(min_length=1, max_length=80),
    limit: int = Query(default=100, ge=1, le=200),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "manager")
        rows = db.execute(
            """SELECT id,company_id,actor_id,entity_type,entity_id,action,
                      version_number,correlation_id,details_json,occurred_at
               FROM audit_events
               WHERE company_id=?
               ORDER BY id DESC
               LIMIT ?""",
            (company_id, limit),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            result.append(item)
        return result

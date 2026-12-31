"""Append-only application audit trail for contract and commercial mutations."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from .auth import authorize_company, current_actor_optional
from .database import connect, is_postgres

router = APIRouter(prefix="/api/audit", tags=["audit-trail"])
GENESIS_HASH = "0" * 64
_HASH_FIELDS = (
    "id",
    "company_id",
    "actor_id",
    "entity_type",
    "entity_id",
    "action",
    "version_number",
    "correlation_id",
    "details_json",
    "occurred_at",
)


def _audit_event_hash(event: dict[str, Any], previous_hash: str) -> str:
    """Return a deterministic SHA-256 digest for one immutable audit event."""
    material = {"previous_hash": previous_hash}
    for field in _HASH_FIELDS:
        value = event[field]
        if field == "occurred_at" and isinstance(value, datetime):
            value = value.astimezone(timezone.utc).isoformat(timespec="microseconds")
        material[field] = value
    canonical = json.dumps(
        material, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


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
            occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            previous_hash TEXT,
            event_hash TEXT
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
        # Additive upgrade for existing SQLite databases. Historical rows stay
        # explicitly unchained; the verifiable chain begins with the first
        # event written by this version and does not rewrite audit history.
        columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(audit_events)").fetchall()
        }
        if "previous_hash" not in columns:
            db.execute("ALTER TABLE audit_events ADD COLUMN previous_hash TEXT")
        if "event_hash" not in columns:
            db.execute("ALTER TABLE audit_events ADD COLUMN event_hash TEXT")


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
    """Write one hash-chained event inside the caller's transaction.

    Store identifiers and state changes only; never pass passwords, tokens,
    contract bodies, attachments or other secrets in the details object.
    """
    actor_id = actor["email"] if actor else "anonymous-development"
    correlation = correlation_id or secrets.token_hex(16)
    details_json = json.dumps(
        details or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    occurred_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")

    if is_postgres():
        # Serialize chain appends per company for the lifetime of the caller's
        # transaction. This avoids two concurrent transactions using the same
        # predecessor hash and producing a fork.
        db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(?, 0))",
            (company_id,),
        )
        # Reserve the identity before hashing so the immutable row ID is also
        # covered by the event digest.
        allocated = db.execute(
            """SELECT nextval(
                   pg_get_serial_sequence('public.audit_events','id')::regclass
               ) AS event_id"""
        ).fetchone()
        event_id = int(allocated["event_id"])
    else:
        # Reserve the SQLite writer lock before reading sqlite_sequence. Most
        # application flows already hold it after their business mutation;
        # direct audit writes acquire it here.
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        allocated = db.execute(
            """SELECT COALESCE(
                   (SELECT seq FROM sqlite_sequence WHERE name='audit_events'), 0
               ) + 1 AS event_id"""
        ).fetchone()
        event_id = int(allocated["event_id"])

    previous = db.execute(
        """SELECT event_hash FROM audit_events
           WHERE company_id=? AND event_hash IS NOT NULL
           ORDER BY id DESC LIMIT 1""",
        (company_id,),
    ).fetchone()
    previous_hash = previous["event_hash"] if previous else GENESIS_HASH
    event = {
        "id": event_id,
        "company_id": company_id,
        "actor_id": actor_id,
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "action": action,
        "version_number": version_number,
        "correlation_id": correlation,
        "details_json": details_json,
        "occurred_at": occurred_at,
    }
    event_hash = _audit_event_hash(event, previous_hash)
    db.execute(
        """INSERT INTO audit_events(
               id,company_id,actor_id,entity_type,entity_id,action,version_number,
               correlation_id,details_json,occurred_at,previous_hash,event_hash
           ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            event_id,
            company_id,
            actor_id,
            entity_type,
            str(entity_id),
            action,
            version_number,
            correlation,
            details_json,
            occurred_at,
            previous_hash,
            event_hash,
        ),
    )



def write_audit_fail_closed(
    db,
    *,
    failure_message: str | None = None,
    **event_fields: Any,
) -> None:
    """Write required audit evidence or abort the caller's business transaction.

    Mutation handlers call this inside their existing transaction. A failed
    audit append must never be reported as a successful business write.
    """
    try:
        write_audit(db, **event_fields)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=failure_message
            or "ثبت رخداد ممیزی در دسترس نیست؛ عملیات انجام نشد و تغییرات بازگردانی شد",
        ) from exc


def verify_audit_integrity(
    db,
    company_id: str,
    *,
    anchor_event_id: int | None = None,
    anchor_hash: str | None = None,
) -> dict[str, Any]:
    """Verify an ordered per-company chain in bounded batches.

    An external checkpoint is optional but required for the strict `valid`
    result. The checkpoint must be stored outside this database and consist of
    the event ID and event hash returned by an earlier successful append.
    """
    expected_previous = GENESIS_HASH
    verified_events = 0
    legacy_events = 0
    unverified_events = 0
    chain_started = False
    errors: list[dict[str, Any]] = []
    chain_head: str | None = None
    chain_head_event_id: int | None = None
    anchor_found = False
    anchor_valid: bool | None = None

    last_seen_id = 0
    while True:
        # Keyset pagination bounds memory on both SQLite and PostgreSQL. A
        # regular psycopg client cursor can buffer its full result set even
        # when fetchmany() is used, so each query is explicitly capped.
        batch = db.execute(
            """SELECT id,company_id,actor_id,entity_type,entity_id,action,
                      version_number,correlation_id,details_json,occurred_at,previous_hash,event_hash
               FROM audit_events
               WHERE company_id=? AND id>?
               ORDER BY id ASC
               LIMIT 256""",
            (company_id, last_seen_id),
        ).fetchall()
        if not batch:
            break
        for raw_row in batch:
            row = dict(raw_row)
            stored_hash = row["event_hash"]
            if not stored_hash:
                if chain_started:
                    unverified_events += 1
                    errors.append({
                        "event_id": row["id"],
                        "reason": "unchained_event_after_chain_start",
                    })
                else:
                    legacy_events += 1
                continue

            chain_started = True
            if row["previous_hash"] != expected_previous:
                errors.append({
                    "event_id": row["id"],
                    "reason": "previous_hash_mismatch",
                })
            calculated = _audit_event_hash(row, expected_previous)
            if calculated != stored_hash:
                errors.append({
                    "event_id": row["id"],
                    "reason": "event_hash_mismatch",
                })
            elif row["previous_hash"] == expected_previous:
                verified_events += 1

            if anchor_event_id is not None and row["id"] == anchor_event_id:
                anchor_found = True
                anchor_valid = hmac.compare_digest(
                    str(stored_hash), str(anchor_hash)
                )

            expected_previous = stored_hash
            chain_head = stored_hash
            chain_head_event_id = row["id"]
        last_seen_id = batch[-1]["id"]

    if anchor_event_id is not None and not anchor_found:
        anchor_valid = False

    chain_valid = not errors
    coverage = (
        "invalid" if unverified_events
        else "partial" if legacy_events
        else "complete" if verified_events
        else "empty"
    )
    # Without an externally persisted checkpoint, the database alone cannot
    # prove that its final event was not deleted or the chain truncated.
    return {
        "company_id": company_id,
        "valid": chain_valid and legacy_events == 0 and anchor_valid is True,
        "chain_valid": chain_valid,
        "coverage": coverage,
        "anchored": anchor_event_id is not None,
        "anchor_event_id": anchor_event_id,
        "anchor_valid": anchor_valid,
        "verified_events": verified_events,
        "legacy_events": legacy_events,
        "unverified_events": unverified_events,
        "integrity_errors": len(errors) + (1 if anchor_valid is False else 0),
        "first_invalid_event_id": (
            errors[0]["event_id"] if errors
            else anchor_event_id if anchor_valid is False
            else None
        ),
        "chain_head_event_id": chain_head_event_id,
        "chain_head": chain_head,
    }


@router.get("/integrity")
def audit_integrity(
    company_id: str = Query(min_length=1, max_length=80),
    anchor_event_id: int | None = Query(default=None, ge=1),
    anchor_hash: str | None = Query(
        default=None,
        min_length=64,
        max_length=64,
        pattern="^[0-9a-f]{64}$",
    ),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    if (anchor_event_id is None) != (anchor_hash is None):
        raise HTTPException(
            422,
            "anchor_event_id and anchor_hash must be supplied together",
        )
    with connect() as db:
        authorize_company(db, actor, company_id, "manager")
        return verify_audit_integrity(
            db,
            company_id,
            anchor_event_id=anchor_event_id,
            anchor_hash=anchor_hash,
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
                      version_number,correlation_id,details_json,occurred_at,
                      previous_hash,event_hash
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

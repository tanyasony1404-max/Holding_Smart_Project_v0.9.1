"""Tenant-scoped retention policy and human review queue for orphaned document objects.

This module deliberately has no object-deletion capability. It can only assess
CLEANUP_PENDING intents, open an append-only review record, place/release a hold,
or mark an item retained. Deletion remains a separately governed operation.
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from .audit import write_audit_fail_closed as write_audit
from .auth import authorize_company, current_actor_optional
from .database import connect, is_postgres
from .documents import EncryptedDocumentStore
from .idempotency import _claim_idempotency, _complete_idempotency

router = APIRouter(prefix="/api/companies/{company_id}", tags=["document-retention"])


class RetentionPolicyInput(BaseModel):
    grace_period_days: int = Field(ge=1, le=36500)
    reason: str = Field(min_length=10, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("reason must contain at least 10 non-space characters")
        return value


class CleanupReviewOpenInput(BaseModel):
    reason: str = Field(min_length=10, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("reason must contain at least 10 non-space characters")
        return value


class RetentionPolicyIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    grace_period_days: int = Field(ge=1, le=36500)
    reason: str = Field(min_length=10, max_length=500)


class CleanupReviewOpenIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    intent_id: str = Field(min_length=1, max_length=80)
    reason: str = Field(min_length=10, max_length=500)


class CleanupReviewDecisionInput(BaseModel):
    action: Literal["HOLD_PLACED", "HOLD_RELEASED", "RETAINED"]
    reason: str = Field(min_length=10, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("reason must contain at least 10 non-space characters")
        return value


class CleanupReviewDecisionIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    intent_id: str = Field(min_length=1, max_length=80)
    action: Literal["HOLD_PLACED", "HOLD_RELEASED", "RETAINED"]
    reason: str = Field(min_length=10, max_length=500)


def initialize_document_retention() -> None:
    """Create append-only SQLite tables; PostgreSQL uses migration 038."""
    if is_postgres():
        return
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS document_retention_policies (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            grace_period_days INTEGER NOT NULL CHECK(grace_period_days BETWEEN 1 AND 36500),
            reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 10 AND 500),
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_document_retention_policies_latest
            ON document_retention_policies(company_id,created_at DESC,id DESC);
        CREATE TRIGGER IF NOT EXISTS trg_document_retention_policies_no_update
        BEFORE UPDATE ON document_retention_policies BEGIN
            SELECT RAISE(ABORT, 'document retention policy history is immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_document_retention_policies_no_delete
        BEFORE DELETE ON document_retention_policies BEGIN
            SELECT RAISE(ABORT, 'document retention policy history cannot be deleted');
        END;

        CREATE TABLE IF NOT EXISTS document_cleanup_review_events (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            intent_id TEXT NOT NULL REFERENCES document_write_intents(id) ON DELETE RESTRICT,
            action TEXT NOT NULL CHECK(action IN (
                'OPENED','HOLD_PLACED','HOLD_RELEASED','RETAINED'
            )),
            reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 10 AND 500),
            actor_user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_document_cleanup_review_events_latest
            ON document_cleanup_review_events(company_id,intent_id,created_at DESC,id DESC);
        CREATE TRIGGER IF NOT EXISTS trg_document_cleanup_review_events_guard_insert
        BEFORE INSERT ON document_cleanup_review_events
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM document_write_intents i
                WHERE i.id=NEW.intent_id AND i.company_id=NEW.company_id
                  AND i.state='CLEANUP_PENDING'
            ) THEN RAISE(ABORT, 'cleanup review requires a tenant-matched CLEANUP_PENDING intent') END;
            SELECT CASE WHEN EXISTS (
                SELECT 1 FROM document_write_intents i
                JOIN contract_documents d ON d.company_id=i.company_id
                  AND (d.intent_id=i.id OR d.object_key=i.object_key OR d.id=i.document_id)
                WHERE i.id=NEW.intent_id AND i.company_id=NEW.company_id
            ) THEN RAISE(ABORT, 'document metadata reference prevents cleanup review') END;
            SELECT CASE WHEN NEW.action='OPENED' AND EXISTS (
                SELECT 1 FROM document_cleanup_review_events e
                WHERE e.company_id=NEW.company_id AND e.intent_id=NEW.intent_id
            ) THEN RAISE(ABORT, 'cleanup review was already opened') END;
            SELECT CASE WHEN NEW.action='HOLD_PLACED' AND COALESCE((
                SELECT e.action FROM document_cleanup_review_events e
                WHERE e.company_id=NEW.company_id AND e.intent_id=NEW.intent_id
                ORDER BY e.created_at DESC,e.id DESC LIMIT 1
            ),'') NOT IN ('OPENED','HOLD_RELEASED')
            THEN RAISE(ABORT, 'cleanup review cannot be placed on hold from its current state') END;
            SELECT CASE WHEN NEW.action='HOLD_RELEASED' AND COALESCE((
                SELECT e.action FROM document_cleanup_review_events e
                WHERE e.company_id=NEW.company_id AND e.intent_id=NEW.intent_id
                ORDER BY e.created_at DESC,e.id DESC LIMIT 1
            ),'') <> 'HOLD_PLACED'
            THEN RAISE(ABORT, 'cleanup review is not on hold') END;
            SELECT CASE WHEN NEW.action='RETAINED' AND COALESCE((
                SELECT e.action FROM document_cleanup_review_events e
                WHERE e.company_id=NEW.company_id AND e.intent_id=NEW.intent_id
                ORDER BY e.created_at DESC,e.id DESC LIMIT 1
            ),'') NOT IN ('OPENED','HOLD_PLACED','HOLD_RELEASED')
            THEN RAISE(ABORT, 'cleanup review cannot be retained from its current state') END;
        END;
        CREATE TRIGGER IF NOT EXISTS trg_document_cleanup_review_events_no_update
        BEFORE UPDATE ON document_cleanup_review_events BEGIN
            SELECT RAISE(ABORT, 'document cleanup review history is immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_document_cleanup_review_events_no_delete
        BEFORE DELETE ON document_cleanup_review_events BEGIN
            SELECT RAISE(ABORT, 'document cleanup review history cannot be deleted');
        END;
        """)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _db_timestamp(value: datetime) -> datetime | str:
    return value if is_postgres() else value.isoformat(timespec="microseconds")


def _as_utc(value) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00").replace(" ", "T", 1))
    else:
        raise ValueError("Unsupported database timestamp")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _actor_user_id(actor: dict | None) -> int:
    return int(actor["user_id"]) if actor is not None else 0


def _latest_policy(db, company_id: str):
    return db.execute(
        """SELECT id,company_id,grace_period_days,reason,created_by,created_at
           FROM document_retention_policies WHERE company_id=?
           ORDER BY created_at DESC,id DESC LIMIT 1""",
        (company_id,),
    ).fetchone()


def _latest_review(db, company_id: str, intent_id: str):
    return db.execute(
        """SELECT id,action,reason,actor_user_id,created_at
           FROM document_cleanup_review_events
           WHERE company_id=? AND intent_id=?
           ORDER BY created_at DESC,id DESC LIMIT 1""",
        (company_id, intent_id),
    ).fetchone()


def _metadata_reference(db, intent: dict) -> bool:
    return db.execute(
        """SELECT 1 FROM contract_documents
           WHERE company_id=? AND (intent_id=? OR object_key=? OR id=?) LIMIT 1""",
        (intent["company_id"], intent["id"], intent["object_key"], intent["document_id"]),
    ).fetchone() is not None


def _verify_orphaned_object(intent: dict) -> tuple[bool, str]:
    """Verify the object is present and decrypts to the immutable recorded digest."""
    try:
        store = EncryptedDocumentStore()
        if not store.exists(intent["object_key"]):
            return False, "encrypted_object_missing"
        plaintext = store.read(
            object_key=intent["object_key"], company_id=intent["company_id"],
            contract_id=int(intent["contract_id"]),
            version_number=int(intent["version_number"]),
            document_id=intent["document_id"],
        )
        if hashlib.sha256(plaintext).hexdigest() != intent["plaintext_sha256"]:
            return False, "plaintext_hash_mismatch"
        ciphertext_digest = store.ciphertext_sha256(intent["object_key"])
        if intent.get("ciphertext_sha256") and ciphertext_digest != intent["ciphertext_sha256"]:
            return False, "ciphertext_hash_mismatch"
        return True, "verified"
    except (HTTPException, OSError, ValueError):
        return False, "encrypted_object_invalid"


def _candidate_record(db, intent, policy, now: datetime) -> dict:
    metadata_reference = _metadata_reference(db, intent)
    latest = _latest_review(db, intent["company_id"], intent["id"])
    review_action = latest["action"] if latest else None
    state_changed_at = _as_utc(intent["updated_at"])
    grace_days = int(policy["grace_period_days"]) if policy else None
    eligible_after = state_changed_at + timedelta(days=grace_days) if grace_days else None
    grace_elapsed = bool(eligible_after and now >= eligible_after)
    object_verified, object_reason = _verify_orphaned_object(intent)

    blockers: list[str] = []
    if policy is None:
        blockers.append("retention_policy_missing")
    if not grace_elapsed:
        blockers.append("grace_period_not_elapsed")
    if metadata_reference:
        blockers.append("document_metadata_reference_exists")
    if not object_verified:
        blockers.append(object_reason)
    if review_action == "HOLD_PLACED":
        blockers.append("review_on_hold")
    if review_action == "RETAINED":
        blockers.append("marked_retained")
    review_state = review_action or "NOT_OPENED"

    return {
        "intent_id": intent["id"],
        "document_id": intent["document_id"],
        "contract_id": int(intent["contract_id"]),
        "version_number": int(intent["version_number"]),
        "state": intent["state"],
        "size_bytes": int(intent["size_bytes"]),
        "cleanup_pending_since": state_changed_at.isoformat(),
        "eligible_after": eligible_after.isoformat() if eligible_after else None,
        "grace_period_days": grace_days,
        "object_verified": object_verified,
        "metadata_reference_exists": metadata_reference,
        "review_state": review_state,
        "blockers": blockers,
        "eligible_for_human_review": not blockers and review_action is None,
    }


@router.get("/document-retention-policy")
def get_document_retention_policy(
    company_id: str,
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "senior_manager")
        policy = _latest_policy(db, company_id)
        return {"company_id": company_id, "configured": policy is not None,
                "policy": dict(policy) if policy else None}


@router.post("/document-retention-policy", status_code=201)
def set_document_retention_policy(
    company_id: str,
    payload: RetentionPolicyInput,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    now = _now()
    policy_id = uuid.uuid4().hex
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "senior_manager")
        operation = "documents.retention_policy.create"
        fingerprint = RetentionPolicyIdempotency(
            company_id=company_id, grace_period_days=payload.grace_period_days,
            reason=payload.reason,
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
        db.execute(
            """INSERT INTO document_retention_policies(
                   id,company_id,grace_period_days,reason,created_by,created_at
               ) VALUES(?,?,?,?,?,?)""",
            (policy_id, company_id, payload.grace_period_days, payload.reason,
             _actor_user_id(actor), _db_timestamp(now)),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="document_retention_policy", entity_id=policy_id,
            action="document.retention_policy_created",
            details={"grace_period_days": payload.grace_period_days},
        )
        result = {
            "id": policy_id, "company_id": company_id,
            "grace_period_days": payload.grace_period_days,
            "created_at": now.isoformat(), "history_is_append_only": True,
        }
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=201, body=result,
        )
        db.commit()
    return result


@router.get("/document-cleanup/candidates")
def list_document_cleanup_candidates(
    company_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "senior_manager")
        policy = _latest_policy(db, company_id)
        rows = db.execute(
            """SELECT id,company_id,contract_id,version_number,document_id,object_key,
                      plaintext_sha256,ciphertext_sha256,size_bytes,state,updated_at
               FROM document_write_intents
               WHERE company_id=? AND state='CLEANUP_PENDING'
               ORDER BY updated_at ASC,id ASC LIMIT ?""",
            (company_id, limit),
        ).fetchall()
        intents = [dict(row) for row in rows]
        records = [_candidate_record(db, row, policy, _now()) for row in intents]
    return {
        "company_id": company_id,
        "retention_policy_configured": policy is not None,
        "grace_period_days": int(policy["grace_period_days"]) if policy else None,
        "count": len(records),
        "candidates": records,
        "deletion_supported": False,
        "automatic_deletion": False,
    }


@router.post("/document-cleanup/intents/{intent_id}/open-review", status_code=201)
def open_document_cleanup_review(
    company_id: str,
    intent_id: str,
    payload: CleanupReviewOpenInput,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    now = _now()
    event_id = uuid.uuid4().hex
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "senior_manager")
        lock_suffix = " FOR UPDATE" if is_postgres() else ""
        raw = db.execute(
            """SELECT id,company_id,contract_id,version_number,document_id,object_key,
                      plaintext_sha256,ciphertext_sha256,size_bytes,state,updated_at
               FROM document_write_intents WHERE id=? AND company_id=?""" + lock_suffix,
            (intent_id, company_id),
        ).fetchone()
        if raw is None:
            raise HTTPException(404, "عملیات سند در شرکت موردنظر یافت نشد")
        operation = "documents.cleanup_review.open"
        fingerprint = CleanupReviewOpenIdempotency(
            company_id=company_id, intent_id=intent_id, reason=payload.reason,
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
        intent = dict(raw)
        if intent["state"] != "CLEANUP_PENDING":
            raise HTTPException(409, "فقط عملیات CLEANUP_PENDING قابل بررسی است")
        policy = _latest_policy(db, company_id)
        if policy is None:
            raise HTTPException(409, "سیاست نگهداری شرکت هنوز تعیین نشده است")
        eligible_after = _as_utc(intent["updated_at"]) + timedelta(days=int(policy["grace_period_days"]))
        if now < eligible_after:
            raise HTTPException(409, "مهلت نگهداری و دوره انتظار هنوز سپری نشده است")
        if _metadata_reference(db, intent):
            raise HTTPException(409, "سند هنوز به فراداده یا سابقه قرارداد ارجاع دارد")
        verified, verification = _verify_orphaned_object(intent)
        if not verified:
            raise HTTPException(409, f"تمامیت یا وجود فایل برای بررسی پاک‌سازی تأیید نشد: {verification}")
        if _latest_review(db, company_id, intent_id) is not None:
            raise HTTPException(409, "برای این عملیات قبلاً پرونده بررسی ایجاد شده است")
        db.execute(
            """INSERT INTO document_cleanup_review_events(
                   id,company_id,intent_id,action,reason,actor_user_id,created_at
               ) VALUES(?,?,?,'OPENED',?,?,?)""",
            (event_id, company_id, intent_id, payload.reason,
             _actor_user_id(actor), _db_timestamp(now)),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="document_cleanup_review", entity_id=event_id,
            action="document.cleanup_review_opened",
            version_number=int(intent["version_number"]),
            details={"intent_id": intent_id, "status": "OPENED"},
        )
        result = {
            "id": event_id, "company_id": company_id, "intent_id": intent_id,
            "action": "OPENED", "created_at": now.isoformat(),
            "deletion_supported": False, "automatic_deletion": False,
        }
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=201, body=result,
        )
        db.commit()
    return result


@router.get("/document-cleanup/reviews")
def list_document_cleanup_reviews(
    company_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "senior_manager")
        events = db.execute(
            """SELECT e.id,e.intent_id,e.action,e.reason,e.actor_user_id,e.created_at,
                      i.contract_id,i.version_number,i.document_id,i.state AS intent_state
               FROM document_cleanup_review_events e
               JOIN document_write_intents i ON i.id=e.intent_id AND i.company_id=e.company_id
               WHERE e.company_id=?
                 AND e.id=(SELECT x.id FROM document_cleanup_review_events x
                           WHERE x.company_id=e.company_id AND x.intent_id=e.intent_id
                           ORDER BY x.created_at DESC,x.id DESC LIMIT 1)
               ORDER BY e.created_at DESC,e.id DESC LIMIT ?""",
            (company_id, limit),
        ).fetchall()
    return {"company_id": company_id, "count": len(events),
            "reviews": [dict(row) for row in events],
            "deletion_supported": False, "automatic_deletion": False}


@router.post("/document-cleanup/intents/{intent_id}/decisions", status_code=201)
def decide_document_cleanup_review(
    company_id: str,
    intent_id: str,
    payload: CleanupReviewDecisionInput,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    now = _now()
    event_id = uuid.uuid4().hex
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "senior_manager")
        lock_suffix = " FOR UPDATE" if is_postgres() else ""
        intent = db.execute(
            "SELECT id,version_number,state FROM document_write_intents WHERE id=? AND company_id=?" + lock_suffix,
            (intent_id, company_id),
        ).fetchone()
        if intent is None:
            raise HTTPException(404, "عملیات سند در شرکت موردنظر یافت نشد")
        operation = "documents.cleanup_review.decision"
        fingerprint = CleanupReviewDecisionIdempotency(
            company_id=company_id, intent_id=intent_id,
            action=payload.action, reason=payload.reason,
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
        if intent["state"] != "CLEANUP_PENDING":
            raise HTTPException(409, "وضعیت عملیات سند دیگر CLEANUP_PENDING نیست")
        latest = _latest_review(db, company_id, intent_id)
        if latest is None:
            raise HTTPException(409, "ابتدا باید پرونده بررسی انسانی ایجاد شود")
        current_action = latest["action"]
        transitions = {
            "HOLD_PLACED": {"OPENED", "HOLD_RELEASED"},
            "HOLD_RELEASED": {"HOLD_PLACED"},
            "RETAINED": {"OPENED", "HOLD_PLACED", "HOLD_RELEASED"},
        }
        if current_action == "RETAINED" or current_action not in transitions[payload.action]:
            raise HTTPException(409, "این تصمیم با وضعیت فعلی پرونده بررسی سازگار نیست")
        db.execute(
            """INSERT INTO document_cleanup_review_events(
                   id,company_id,intent_id,action,reason,actor_user_id,created_at
               ) VALUES(?,?,?,?,?,?,?)""",
            (event_id, company_id, intent_id, payload.action, payload.reason,
             _actor_user_id(actor), _db_timestamp(now)),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="document_cleanup_review", entity_id=event_id,
            action="document.cleanup_review_decision_recorded",
            version_number=int(intent["version_number"]),
            details={"intent_id": intent_id, "decision": payload.action,
                     "previous_decision": current_action},
        )
        result = {
            "id": event_id, "company_id": company_id, "intent_id": intent_id,
            "action": payload.action, "created_at": now.isoformat(),
            "object_deleted": False, "automatic_deletion": False,
        }
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=201, body=result,
        )
        db.commit()
    return result

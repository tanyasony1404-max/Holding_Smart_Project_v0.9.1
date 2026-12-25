"""Tenant-scoped OCR/extraction job ledger and human-review provenance.

This slice deliberately establishes the durable queue and review boundary. The
external OCR engine runner is a separate worker concern; this module never runs
OCR inside an HTTP request and never changes the encrypted source document.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .audit import write_audit
from .auth import authorize_company, current_actor_optional
from .database import connect, is_postgres
from .documents import _document_key

router = APIRouter(prefix="/api", tags=["document-extraction"])

MAX_EXTRACTED_TEXT_CHARS = 250_000
MAX_REVIEW_NOTE_CHARS = 2_000
MAX_LEASE_SECONDS = 15 * 60
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._~:-]{16,128}$")
_WORKER_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_LANGUAGES = {"fas", "eng", "fas+eng"}
_ENGINE_ID = "tesseract"
_FAILURE_CODES = {
    "ENGINE_UNAVAILABLE",
    "UNSUPPORTED_FORMAT",
    "OCR_TIMEOUT",
    "OCR_FAILED",
    "SOURCE_HASH_MISMATCH",
    "OUTPUT_LIMIT",
    "WORKER_INTERRUPTED",
    "LANGUAGE_PACK_MISSING",
    "PDF_RENDERER_UNAVAILABLE",
    "IMAGE_PROCESSOR_UNAVAILABLE",
    "PAGE_LIMIT_EXCEEDED",
    "PAGE_GEOMETRY_LIMIT",
    "RENDER_FAILED",
}


class ExtractionJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    languages: Literal["fas", "eng", "fas+eng"] = "fas+eng"


class ExtractionReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected"]
    corrected_text: str | None = Field(default=None, max_length=MAX_EXTRACTED_TEXT_CHARS)
    note: str = Field(default="", max_length=MAX_REVIEW_NOTE_CHARS)


def initialize_document_extraction() -> None:
    """Create the local SQLite ledger. PostgreSQL uses migration 045."""
    if is_postgres():
        return
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS document_extraction_jobs (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            contract_id INTEGER NOT NULL,
            version_number INTEGER NOT NULL CHECK(version_number > 0),
            document_id TEXT NOT NULL REFERENCES contract_documents(id) ON DELETE RESTRICT,
            source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
            engine_id TEXT NOT NULL CHECK(engine_id='tesseract'),
            languages TEXT NOT NULL CHECK(languages IN ('fas','eng','fas+eng')),
            idempotency_key TEXT NOT NULL CHECK(length(idempotency_key) BETWEEN 16 AND 128),
            requested_by TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'QUEUED'
                CHECK(state IN ('QUEUED','RUNNING','REVIEW_REQUIRED','FAILED')),
            lease_owner TEXT,
            lease_expires_at TEXT,
            attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count >= 0),
            engine_version TEXT,
            extracted_text_ciphertext BLOB CHECK(
                extracted_text_ciphertext IS NULL OR length(extracted_text_ciphertext) <= 1000028
            ),
            extracted_text_sha256 TEXT CHECK(
                extracted_text_sha256 IS NULL OR length(extracted_text_sha256)=64
            ),
            average_confidence REAL CHECK(
                average_confidence IS NULL OR (average_confidence >= 0 AND average_confidence <= 100)
            ),
            pages_processed INTEGER CHECK(
                pages_processed IS NULL OR (pages_processed >= 1 AND pages_processed <= 500)
            ),
            error_code TEXT,
            review_status TEXT NOT NULL DEFAULT 'PENDING'
                CHECK(review_status IN ('PENDING','APPROVED','REJECTED')),
            reviewed_text_ciphertext BLOB CHECK(
                reviewed_text_ciphertext IS NULL OR length(reviewed_text_ciphertext) <= 1000028
            ),
            reviewed_text_sha256 TEXT CHECK(
                reviewed_text_sha256 IS NULL OR length(reviewed_text_sha256)=64
            ),
            reviewed_by TEXT,
            reviewed_at TEXT,
            review_note TEXT CHECK(review_note IS NULL OR length(review_note) <= 2000),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            started_at TEXT,
            completed_at TEXT,
            UNIQUE(company_id,document_id,idempotency_key),
            FOREIGN KEY(contract_id,version_number)
                REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT,
            CHECK(
                (state='REVIEW_REQUIRED' AND extracted_text_ciphertext IS NOT NULL
                    AND extracted_text_sha256 IS NOT NULL AND completed_at IS NOT NULL)
                OR state<>'REVIEW_REQUIRED'
            ),
            CHECK(
                (review_status='PENDING' AND reviewed_text_ciphertext IS NULL
                    AND reviewed_text_sha256 IS NULL AND reviewed_by IS NULL AND reviewed_at IS NULL)
                OR (review_status='APPROVED' AND state='REVIEW_REQUIRED'
                    AND reviewed_text_ciphertext IS NOT NULL AND reviewed_text_sha256 IS NOT NULL
                    AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
                OR (review_status='REJECTED' AND state='REVIEW_REQUIRED'
                    AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
            )
        );
        CREATE INDEX IF NOT EXISTS ix_document_extraction_queue
            ON document_extraction_jobs(state,lease_expires_at,created_at);
        CREATE INDEX IF NOT EXISTS ix_document_extraction_company_contract
            ON document_extraction_jobs(company_id,contract_id,document_id,created_at DESC);

        CREATE TRIGGER IF NOT EXISTS trg_document_extraction_insert_guard
        BEFORE INSERT ON document_extraction_jobs
        WHEN
            NEW.state<>'QUEUED'
            OR NEW.review_status<>'PENDING'
            OR NEW.attempt_count<>0
            OR NEW.lease_owner IS NOT NULL
            OR NEW.lease_expires_at IS NOT NULL
            OR NEW.engine_version IS NOT NULL
            OR NEW.extracted_text_ciphertext IS NOT NULL
            OR NEW.extracted_text_sha256 IS NOT NULL
            OR NEW.average_confidence IS NOT NULL
            OR NEW.pages_processed IS NOT NULL
            OR NEW.error_code IS NOT NULL
            OR NEW.reviewed_text_ciphertext IS NOT NULL
            OR NEW.reviewed_text_sha256 IS NOT NULL
            OR NEW.reviewed_by IS NOT NULL
            OR NEW.reviewed_at IS NOT NULL
            OR NEW.review_note IS NOT NULL
            OR NEW.started_at IS NOT NULL
            OR NEW.completed_at IS NOT NULL
            OR NOT EXISTS (
                SELECT 1 FROM contract_documents d
                WHERE d.id=NEW.document_id
                  AND d.company_id=NEW.company_id
                  AND d.contract_id=NEW.contract_id
                  AND d.version_number=NEW.version_number
                  AND d.sha256=NEW.source_sha256
            )
        BEGIN
            SELECT RAISE(ABORT, 'document extraction source identity does not match the immutable document');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_document_extraction_update_guard
        BEFORE UPDATE ON document_extraction_jobs
        WHEN
            OLD.id IS NOT NEW.id
            OR OLD.company_id IS NOT NEW.company_id
            OR OLD.contract_id IS NOT NEW.contract_id
            OR OLD.version_number IS NOT NEW.version_number
            OR OLD.document_id IS NOT NEW.document_id
            OR OLD.source_sha256 IS NOT NEW.source_sha256
            OR OLD.engine_id IS NOT NEW.engine_id
            OR OLD.languages IS NOT NEW.languages
            OR OLD.idempotency_key IS NOT NEW.idempotency_key
            OR OLD.requested_by IS NOT NEW.requested_by
            OR OLD.created_at IS NOT NEW.created_at
            OR NEW.attempt_count < OLD.attempt_count
            OR (OLD.extracted_text_ciphertext IS NOT NULL
                AND OLD.extracted_text_ciphertext IS NOT NEW.extracted_text_ciphertext)
            OR (
                (OLD.extracted_text_ciphertext IS NOT NEW.extracted_text_ciphertext
                 OR OLD.extracted_text_sha256 IS NOT NEW.extracted_text_sha256
                 OR OLD.engine_version IS NOT NEW.engine_version
                 OR OLD.average_confidence IS NOT NEW.average_confidence
                 OR OLD.pages_processed IS NOT NEW.pages_processed)
                AND NOT (OLD.state='RUNNING' AND NEW.state='REVIEW_REQUIRED')
            )
            OR (
                (OLD.error_code IS NOT NEW.error_code
                 OR OLD.completed_at IS NOT NEW.completed_at)
                AND NOT (OLD.state='RUNNING' AND NEW.state IN ('REVIEW_REQUIRED','FAILED'))
            )
            OR (
                (OLD.lease_owner IS NOT NEW.lease_owner
                 OR OLD.lease_expires_at IS NOT NEW.lease_expires_at)
                AND NOT (
                    NEW.state='RUNNING'
                    OR (OLD.state='RUNNING' AND NEW.state IN ('REVIEW_REQUIRED','FAILED'))
                )
            )
            OR (OLD.review_status<>'PENDING' AND (
                OLD.review_status IS NOT NEW.review_status
                OR OLD.reviewed_text_ciphertext IS NOT NEW.reviewed_text_ciphertext
                OR OLD.reviewed_text_sha256 IS NOT NEW.reviewed_text_sha256
                OR OLD.reviewed_by IS NOT NEW.reviewed_by
                OR OLD.reviewed_at IS NOT NEW.reviewed_at
                OR OLD.review_note IS NOT NEW.review_note
            ))
            OR (
                (OLD.reviewed_text_ciphertext IS NOT NEW.reviewed_text_ciphertext
                 OR OLD.reviewed_text_sha256 IS NOT NEW.reviewed_text_sha256
                 OR OLD.reviewed_by IS NOT NEW.reviewed_by
                 OR OLD.reviewed_at IS NOT NEW.reviewed_at
                 OR OLD.review_note IS NOT NEW.review_note)
                AND NOT (
                    OLD.state='REVIEW_REQUIRED'
                    AND OLD.review_status='PENDING'
                    AND NEW.review_status IN ('APPROVED','REJECTED')
                )
            )
            OR (OLD.state IS NOT NEW.state AND NOT (
                (OLD.state='QUEUED' AND NEW.state IN ('RUNNING','FAILED'))
                OR (OLD.state='RUNNING' AND NEW.state IN ('RUNNING','REVIEW_REQUIRED','FAILED'))
            ))
            OR (OLD.review_status IS NOT NEW.review_status AND NOT (
                OLD.review_status='PENDING' AND NEW.review_status IN ('APPROVED','REJECTED')
                AND OLD.state='REVIEW_REQUIRED'
            ))
        BEGIN
            SELECT RAISE(ABORT, 'document extraction identity or state transition is immutable');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_document_extraction_no_delete
        BEFORE DELETE ON document_extraction_jobs
        BEGIN
            SELECT RAISE(ABORT, 'document extraction provenance is append-only');
        END;
        """)


def _requester(actor: dict[str, Any] | None) -> str:
    return str(actor.get("email") or actor.get("user_id")) if actor else "anonymous-development"


def _extraction_encryption_key() -> bytes:
    """Derive a document-extraction-only AES key using domain separation."""
    return hmac.new(
        _document_key(),
        b"holding-smart/document-extraction/encryption-key/v1",
        hashlib.sha256,
    ).digest()


def _text_aad(row: dict[str, Any], kind: str) -> bytes:
    return (
        "holding-smart/document-extraction/v1:"
        f"{kind}:{row['company_id']}:{row['contract_id']}:{row['version_number']}:"
        f"{row['document_id']}:{row['id']}:{row['source_sha256']}"
    ).encode("utf-8")


def _encrypt_job_text(row: dict[str, Any], kind: str, value: str) -> bytes:
    nonce = secrets.token_bytes(12)
    encrypted = AESGCM(_extraction_encryption_key()).encrypt(
        nonce, value.encode("utf-8"), _text_aad(row, kind)
    )
    return nonce + encrypted


def _decrypt_job_text(row: dict[str, Any], kind: str, value: bytes | None) -> str:
    if value is None or len(value) < 28:
        raise HTTPException(500, "متن استخراج‌شده رمزگذاری‌شده معتبر نیست")
    try:
        plaintext = AESGCM(_extraction_encryption_key()).decrypt(
            value[:12], value[12:], _text_aad(row, kind)
        )
        return plaintext.decode("utf-8")
    except (InvalidTag, UnicodeDecodeError) as exc:
        raise HTTPException(500, "صحت متن استخراج‌شده قابل تأیید نیست") from exc


def _job_view(row, *, include_text: bool = False) -> dict[str, Any]:
    value = dict(row)
    allowed = {
        "id", "company_id", "contract_id", "version_number", "document_id",
        "source_sha256", "engine_id", "languages", "requested_by", "state",
        "attempt_count", "engine_version", "extracted_text_sha256",
        "average_confidence", "pages_processed", "error_code", "review_status",
        "reviewed_text_sha256", "reviewed_by", "reviewed_at", "review_note",
        "created_at", "updated_at", "started_at", "completed_at",
    }
    result = {key: value.get(key) for key in allowed if key in value}
    if include_text and value.get("state") == "REVIEW_REQUIRED":
        if value.get("review_status") == "APPROVED":
            result["reviewed_text"] = _decrypt_job_text(
                value, "reviewed", value.get("reviewed_text_ciphertext")
            )
        elif value.get("review_status") == "PENDING":
            result["extracted_text"] = _decrypt_job_text(
                value, "raw", value.get("extracted_text_ciphertext")
            )
    return result


def enqueue_document_extraction(
    *,
    contract_id: int,
    document_id: str,
    company_id: str,
    languages: str,
    idempotency_key: str,
    actor: dict[str, Any] | None,
) -> tuple[dict[str, Any], bool]:
    if languages not in _LANGUAGES:
        raise HTTPException(422, "زبان استخراج پشتیبانی نمی‌شود")
    if not _IDEMPOTENCY_RE.fullmatch(idempotency_key or ""):
        raise HTTPException(422, "کلید Idempotency معتبر نیست")
    requester = _requester(actor)
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        document = db.execute(
            """SELECT id,company_id,contract_id,version_number,sha256,media_type
               FROM contract_documents
               WHERE id=? AND contract_id=? AND company_id=?""",
            (document_id, contract_id, company_id),
        ).fetchone()
        if document is None:
            raise HTTPException(404, "سند قرارداد یافت نشد")
        job_id = uuid.uuid4().hex
        inserted = db.execute(
            """INSERT INTO document_extraction_jobs(
                   id,company_id,contract_id,version_number,document_id,source_sha256,
                   engine_id,languages,idempotency_key,requested_by,state
               ) VALUES(?,?,?,?,?,?,?,?,?,?,'QUEUED')
               ON CONFLICT(company_id,document_id,idempotency_key) DO NOTHING""",
            (
                job_id, company_id, contract_id, document["version_number"],
                document_id, document["sha256"], _ENGINE_ID, languages,
                idempotency_key, requester,
            ),
        )
        if inserted.rowcount != 1:
            existing = db.execute(
                """SELECT * FROM document_extraction_jobs
                   WHERE company_id=? AND document_id=? AND idempotency_key=?""",
                (company_id, document_id, idempotency_key),
            ).fetchone()
            same_request = (
                existing is not None
                and existing["source_sha256"] == document["sha256"]
                and existing["languages"] == languages
                and existing["engine_id"] == _ENGINE_ID
                and existing["requested_by"] == requester
            )
            if not same_request:
                raise HTTPException(409, "کلید Idempotency قبلاً برای درخواست استخراج دیگری استفاده شده است")
            return _job_view(existing), True

        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="document_extraction",
            entity_id=job_id,
            action="extraction_queued",
            version_number=int(document["version_number"]),
            details={
                "document_id": document_id,
                "source_sha256": document["sha256"],
                "engine_id": _ENGINE_ID,
                "languages": languages,
            },
        )
        row = db.execute(
            "SELECT * FROM document_extraction_jobs WHERE id=? AND company_id=?",
            (job_id, company_id),
        ).fetchone()
        return _job_view(row), False


def claim_document_extraction_job(
    *, company_id: str, worker_id: str, lease_seconds: int = 300,
    job_id: str | None = None, actor: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if not _WORKER_ID_RE.fullmatch(worker_id or ""):
        raise ValueError("Invalid worker identifier")
    if not 30 <= int(lease_seconds) <= MAX_LEASE_SECONDS:
        raise ValueError("lease_seconds is outside the permitted range")
    now = datetime.now(timezone.utc)
    expires = (now + timedelta(seconds=int(lease_seconds))).isoformat(timespec="seconds")
    now_text = now.isoformat(timespec="seconds")
    with connect() as db:
        if is_postgres() and actor is None:
            raise HTTPException(401, "هویت worker برای پردازش استخراج الزامی است")
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        statement = (
            "SELECT * FROM document_extraction_jobs "
            "WHERE company_id=? AND (state='QUEUED' OR "
            "(state='RUNNING' AND lease_expires_at<=?))"
        )
        params: list[Any] = [company_id, now_text]
        if job_id:
            statement += " AND id=?"
            params.append(job_id)
        statement += " ORDER BY created_at,id LIMIT 1"
        if is_postgres():
            statement += " FOR UPDATE SKIP LOCKED"
        row = db.execute(statement, tuple(params)).fetchone()
        if row is None:
            return None
        db.execute(
            """UPDATE document_extraction_jobs
               SET state='RUNNING',lease_owner=?,lease_expires_at=?,
                   attempt_count=attempt_count+1,started_at=COALESCE(started_at,?),
                   updated_at=?
               WHERE id=? AND company_id=?""",
            (worker_id, expires, now_text, now_text, row["id"], company_id),
        )
        write_audit(
            db, company_id=company_id, actor=actor, entity_type="document_extraction",
            entity_id=row["id"], action="extraction_claimed",
            version_number=int(row["version_number"]),
            details={"worker_id": worker_id, "attempt": int(row["attempt_count"]) + 1},
        )
        claimed = db.execute(
            "SELECT * FROM document_extraction_jobs WHERE id=? AND company_id=?",
            (row["id"], company_id),
        ).fetchone()
        return dict(claimed)


def renew_document_extraction_lease(
    *,
    company_id: str,
    job_id: str,
    worker_id: str,
    actor: dict[str, Any] | None = None,
    lease_seconds: int = MAX_LEASE_SECONDS,
) -> bool:
    """Extend a live worker lease without changing its job identity or state."""
    if not _WORKER_ID_RE.fullmatch(worker_id or ""):
        raise ValueError("Invalid worker identifier")
    if not 30 <= int(lease_seconds) <= MAX_LEASE_SECONDS:
        raise ValueError("lease_seconds is outside the permitted range")
    now = datetime.now(timezone.utc)
    now_text = now.isoformat(timespec="seconds")
    expires = (now + timedelta(seconds=int(lease_seconds))).isoformat(timespec="seconds")
    with connect() as db:
        if is_postgres() and actor is None:
            raise HTTPException(401, "هویت worker برای تمدید اجاره استخراج الزامی است")
        authorize_company(db, actor, company_id, "specialist")
        updated = db.execute(
            """UPDATE document_extraction_jobs
               SET lease_expires_at=?,updated_at=?
               WHERE id=? AND company_id=? AND state='RUNNING'
                 AND lease_owner=? AND lease_expires_at>?""",
            (expires, now_text, job_id, company_id, worker_id, now_text),
        )
        return updated.rowcount == 1


def complete_document_extraction_job(
    *,
    company_id: str, job_id: str, worker_id: str, engine_version: str,
    extracted_text: str, pages_processed: int, average_confidence: float | None,
    actor: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not _WORKER_ID_RE.fullmatch(worker_id or ""):
        raise ValueError("Invalid worker identifier")
    if not engine_version or len(engine_version) > 80:
        raise ValueError("Invalid extraction engine version")
    if not isinstance(extracted_text, str) or not extracted_text.strip():
        raise ValueError("Extracted text must not be empty")
    if len(extracted_text) > MAX_EXTRACTED_TEXT_CHARS:
        raise ValueError("Extracted text exceeds the configured limit")
    if not 1 <= int(pages_processed) <= 500:
        raise ValueError("pages_processed is outside the permitted range")
    if average_confidence is not None and not 0 <= float(average_confidence) <= 100:
        raise ValueError("average_confidence must be between 0 and 100")
    digest = hashlib.sha256(extracted_text.encode("utf-8")).hexdigest()
    now_text = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as db:
        if is_postgres() and actor is None:
            raise HTTPException(401, "هویت worker برای ثبت نتیجه استخراج الزامی است")
        authorize_company(db, actor, company_id, "specialist")
        row = db.execute(
            """SELECT * FROM document_extraction_jobs
               WHERE id=? AND company_id=? AND state='RUNNING'
                 AND lease_owner=? AND lease_expires_at>?""",
            (job_id, company_id, worker_id, now_text),
        ).fetchone()
        if row is None:
            raise HTTPException(409, "اجاره پردازش منقضی شده یا این کار به worker دیگری واگذار شده است")
        encrypted_text = _encrypt_job_text(dict(row), "raw", extracted_text)
        updated = db.execute(
            """UPDATE document_extraction_jobs
               SET state='REVIEW_REQUIRED',engine_version=?,extracted_text_ciphertext=?,
                   extracted_text_sha256=?,pages_processed=?,average_confidence=?,
                   completed_at=?,updated_at=?,lease_owner=NULL,lease_expires_at=NULL
               WHERE id=? AND company_id=? AND state='RUNNING' AND lease_owner=?""",
            (
                engine_version, encrypted_text, digest, int(pages_processed),
                average_confidence, now_text, now_text, job_id, company_id, worker_id,
            ),
        )
        if updated.rowcount != 1:
            raise HTTPException(409, "وضعیت کار استخراج هم‌زمان تغییر کرده است")
        write_audit(
            db, company_id=company_id, actor=actor, entity_type="document_extraction",
            entity_id=job_id, action="extraction_completed",
            version_number=int(row["version_number"]),
            details={
                "extracted_text_sha256": digest,
                "pages_processed": int(pages_processed),
                "average_confidence": average_confidence,
                "engine_version": engine_version,
            },
        )
        result = db.execute(
            "SELECT * FROM document_extraction_jobs WHERE id=? AND company_id=?",
            (job_id, company_id),
        ).fetchone()
        return dict(result)


def fail_document_extraction_job(
    *, company_id: str, job_id: str, worker_id: str, error_code: str,
    actor: dict[str, Any] | None = None,
) -> None:
    if error_code not in _FAILURE_CODES:
        raise ValueError("Unsupported extraction error code")
    now_text = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as db:
        if is_postgres() and actor is None:
            raise HTTPException(401, "هویت worker برای ثبت خطای استخراج الزامی است")
        authorize_company(db, actor, company_id, "specialist")
        row = db.execute(
            """SELECT version_number FROM document_extraction_jobs
               WHERE id=? AND company_id=? AND state='RUNNING'
                 AND lease_owner=? AND lease_expires_at>?""",
            (job_id, company_id, worker_id, now_text),
        ).fetchone()
        if row is None:
            raise HTTPException(409, "اجاره پردازش منقضی شده یا این کار به worker دیگری واگذار شده است")
        db.execute(
            """UPDATE document_extraction_jobs
               SET state='FAILED',error_code=?,completed_at=?,updated_at=?,
                   lease_owner=NULL,lease_expires_at=NULL
               WHERE id=? AND company_id=? AND state='RUNNING' AND lease_owner=?""",
            (error_code, now_text, now_text, job_id, company_id, worker_id),
        )
        write_audit(
            db, company_id=company_id, actor=actor, entity_type="document_extraction",
            entity_id=job_id, action="extraction_failed",
            version_number=int(row["version_number"]),
            details={"error_code": error_code},
        )


@router.post("/contracts/{contract_id}/documents/{document_id}/extraction-jobs", status_code=202)
def create_document_extraction_job(
    contract_id: int,
    document_id: str,
    payload: ExtractionJobRequest,
    company_id: str = Query(min_length=1, max_length=80),
    idempotency_key: str = Header(alias="Idempotency-Key"),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    job, replayed = enqueue_document_extraction(
        contract_id=contract_id, document_id=document_id, company_id=company_id,
        languages=payload.languages, idempotency_key=idempotency_key, actor=actor,
    )
    return {**job, "idempotent_replay": replayed}


@router.get("/contracts/{contract_id}/documents/{document_id}/extraction-jobs")
def list_document_extraction_jobs(
    contract_id: int,
    document_id: str,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        document = db.execute(
            """SELECT id FROM contract_documents
               WHERE id=? AND contract_id=? AND company_id=?""",
            (document_id, contract_id, company_id),
        ).fetchone()
        if document is None:
            raise HTTPException(404, "سند قرارداد یافت نشد")
        rows = db.execute(
            """SELECT * FROM document_extraction_jobs
               WHERE company_id=? AND contract_id=? AND document_id=?
               ORDER BY created_at DESC,id DESC LIMIT 100""",
            (company_id, contract_id, document_id),
        ).fetchall()
        return [_job_view(row) for row in rows]


@router.get("/contracts/{contract_id}/documents/{document_id}/extraction-jobs/{job_id}")
def get_document_extraction_job(
    contract_id: int,
    document_id: str,
    job_id: str,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        row = db.execute(
            """SELECT * FROM document_extraction_jobs
               WHERE id=? AND company_id=? AND contract_id=? AND document_id=?""",
            (job_id, company_id, contract_id, document_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "درخواست استخراج سند یافت نشد")
        return _job_view(row, include_text=True)


@router.post("/contracts/{contract_id}/documents/{document_id}/extraction-jobs/{job_id}/review")
def review_document_extraction_job(
    contract_id: int,
    document_id: str,
    job_id: str,
    payload: ExtractionReviewRequest,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    requester = _requester(actor)
    now_text = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as db:
        authorize_company(db, actor, company_id, "manager")
        row = db.execute(
            """SELECT * FROM document_extraction_jobs
               WHERE id=? AND company_id=? AND contract_id=? AND document_id=?""",
            (job_id, company_id, contract_id, document_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "درخواست استخراج سند یافت نشد")
        if row["state"] != "REVIEW_REQUIRED" or row["review_status"] != "PENDING":
            raise HTTPException(409, "این نتیجه آماده بازبینی نیست یا قبلاً تعیین تکلیف شده است")
        reviewed_text = None
        reviewed_hash = None
        reviewed_ciphertext = None
        if payload.decision == "approved":
            reviewed_text = payload.corrected_text
            if reviewed_text is None:
                reviewed_text = _decrypt_job_text(dict(row), "raw", row["extracted_text_ciphertext"])
            if not reviewed_text.strip():
                raise HTTPException(422, "متن تأییدشده نمی‌تواند خالی باشد")
            reviewed_hash = hashlib.sha256(reviewed_text.encode("utf-8")).hexdigest()
            reviewed_ciphertext = _encrypt_job_text(dict(row), "reviewed", reviewed_text)
        updated = db.execute(
            """UPDATE document_extraction_jobs
               SET review_status=?,reviewed_text_ciphertext=?,reviewed_text_sha256=?,
                   reviewed_by=?,reviewed_at=?,review_note=?,updated_at=?
               WHERE id=? AND company_id=? AND state='REVIEW_REQUIRED'
                 AND review_status='PENDING'""",
            (
                payload.decision.upper(), reviewed_ciphertext, reviewed_hash,
                requester, now_text, payload.note.strip() or None, now_text,
                job_id, company_id,
            ),
        )
        if updated.rowcount != 1:
            raise HTTPException(409, "نتیجه استخراج قبلاً توسط کاربر دیگری بازبینی شده است")
        write_audit(
            db, company_id=company_id, actor=actor, entity_type="document_extraction",
            entity_id=job_id, action=f"extraction_{payload.decision}",
            version_number=int(row["version_number"]),
            details={
                "document_id": document_id,
                "extracted_text_sha256": row["extracted_text_sha256"],
                "reviewed_text_sha256": reviewed_hash,
                "review_note_present": bool(payload.note.strip()),
            },
        )
        updated = db.execute(
            "SELECT * FROM document_extraction_jobs WHERE id=? AND company_id=?",
            (job_id, company_id),
        ).fetchone()
        return _job_view(updated)


def get_approved_document_extraction_text(
    *, company_id: str, document_id: str,
    actor: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Return only explicitly reviewed text for a later search/index workflow."""
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        row = db.execute(
            """SELECT id,company_id,contract_id,version_number,document_id,source_sha256,
                      languages,engine_id,engine_version,reviewed_text_ciphertext,
                      reviewed_text_sha256,reviewed_by,reviewed_at
               FROM document_extraction_jobs
               WHERE company_id=? AND document_id=? AND state='REVIEW_REQUIRED'
                 AND review_status='APPROVED'
               ORDER BY reviewed_at DESC,id DESC LIMIT 1""",
            (company_id, document_id),
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        encrypted = result.pop("reviewed_text_ciphertext")
        result["reviewed_text"] = _decrypt_job_text(result, "reviewed", encrypted)
        return result

"""Version-bound contract signature evidence registration.

This module records that a manager attached a signed-copy artifact to an
approved contract version. It does NOT validate the legal authority of a
signer or the cryptographic authenticity of an electronic signature.
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from .auth import authorize_company, current_actor_optional, require_actor
from .audit import write_audit_fail_closed as write_audit
from .database import connect, is_postgres
from .documents import EncryptedDocumentStore
from .idempotency import _claim_idempotency, _complete_idempotency
from .workflow import APPROVAL_STAGES

router = APIRouter(prefix="/api", tags=["contract-signature-evidence"])
ALLOWED_EVIDENCE_MEDIA_TYPES = {"application/pdf", "image/png", "image/jpeg"}


class SignatureEvidenceCreate(BaseModel):
    signer_name: str = Field(min_length=1, max_length=240)
    signer_capacity: str = Field(min_length=1, max_length=160)
    authority_reference: str = Field(min_length=1, max_length=240)
    signing_method: Literal["manual", "electronic"]
    signed_at: datetime
    evidence_document_id: str = Field(min_length=1, max_length=64)

    @field_validator("signer_name", "signer_capacity", "authority_reference", "evidence_document_id")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("این فیلد الزامی است")
        return value

    @model_validator(mode="after")
    def require_timezone(self):
        if self.signed_at.tzinfo is None or self.signed_at.utcoffset() is None:
            raise ValueError("زمان امضا باید همراه منطقه زمانی باشد")
        return self


class SignatureEvidenceReview(BaseModel):
    decision: Literal["accepted", "rejected"]
    review_note: str = Field(min_length=1, max_length=2000)

    @field_validator("review_note")
    @classmethod
    def trim_review_note(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("شرح بررسی الزامی است")
        return value


class SignatureEvidenceCreateIdempotency(BaseModel):
    company_id: str
    contract_id: int
    expected_version: int
    signer_name: str
    signer_capacity: str
    authority_reference: str
    signing_method: Literal["manual", "electronic"]
    signed_at_utc: str
    evidence_document_id: str


class SignatureEvidenceReviewIdempotency(BaseModel):
    company_id: str
    contract_id: int
    evidence_id: str
    evidence_version: int
    reviewer: str
    decision: Literal["accepted", "rejected"]
    review_note: str


class SignatureEvidenceResponse(BaseModel):
    id: str
    company_id: str
    contract_id: int
    version_number: int
    current_version_number: int | None = None
    signer_name: str
    signer_capacity: str
    authority_reference: str
    signing_method: Literal["manual", "electronic"]
    signed_at: datetime
    evidence_document_id: str
    evidence_sha256: str
    verification_status: Literal["recorded_unverified"]
    recorded_by: str
    created_at: datetime
    review_status: Literal["pending_review", "accepted", "rejected"] = "pending_review"
    last_reviewed_by: str | None = None
    last_reviewed_at: datetime | None = None
    review_note: str | None = None


def initialize_contract_signatures() -> None:
    """Create the local SQLite signature-evidence register and its guards."""
    if is_postgres():
        return
    with connect() as db:
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_contracts_company_id "
            "ON contracts(company_id,id)"
        )
        db.executescript("""
        CREATE TABLE IF NOT EXISTS contract_signatures (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            contract_id INTEGER NOT NULL,
            version_number INTEGER NOT NULL CHECK(version_number > 0),
            signer_name TEXT NOT NULL CHECK(length(trim(signer_name)) > 0),
            signer_capacity TEXT NOT NULL CHECK(length(trim(signer_capacity)) > 0),
            authority_reference TEXT NOT NULL CHECK(length(trim(authority_reference)) > 0),
            signing_method TEXT NOT NULL CHECK(signing_method IN ('manual','electronic')),
            signed_at TEXT NOT NULL,
            evidence_document_id TEXT NOT NULL,
            evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256) = 64),
            verification_status TEXT NOT NULL DEFAULT 'recorded_unverified'
                CHECK(verification_status='recorded_unverified'),
            recorded_by TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(company_id,contract_id)
                REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
            FOREIGN KEY(contract_id,version_number)
                REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT,
            FOREIGN KEY(evidence_document_id)
                REFERENCES contract_documents(id) ON DELETE RESTRICT,
            UNIQUE(company_id,contract_id,version_number,evidence_document_id,signer_name,authority_reference)
        );
        CREATE INDEX IF NOT EXISTS ix_contract_signatures_company_contract
            ON contract_signatures(company_id,contract_id,version_number,signed_at,id);

        CREATE TRIGGER IF NOT EXISTS trg_contract_signatures_insert_guard
        BEFORE INSERT ON contract_signatures
        WHEN NOT EXISTS (
            SELECT 1
            FROM contracts c
            JOIN contract_documents d
              ON d.id=NEW.evidence_document_id
             AND d.company_id=c.company_id
             AND d.contract_id=c.id
             AND d.version_number=NEW.version_number
            WHERE c.company_id=NEW.company_id
              AND c.id=NEW.contract_id
              AND c.status='approved'
              AND c.approved_version=c.current_version
              AND c.current_version=NEW.version_number
              AND c.archive_status='active'
              AND d.sha256=NEW.evidence_sha256
              AND d.media_type IN ('application/pdf','image/png','image/jpeg')
        )
        BEGIN
            SELECT RAISE(ABORT, 'signature evidence must match the approved active contract version and its signed-copy document');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contract_signatures_no_update
        BEFORE UPDATE ON contract_signatures
        BEGIN
            SELECT RAISE(ABORT, 'contract signature evidence is immutable');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contract_signatures_no_delete
        BEFORE DELETE ON contract_signatures
        BEGIN
            SELECT RAISE(ABORT, 'contract signature evidence cannot be deleted');
        END;

        CREATE TABLE IF NOT EXISTS contract_signature_reviews (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            contract_id INTEGER NOT NULL,
            signature_id TEXT NOT NULL REFERENCES contract_signatures(id) ON DELETE RESTRICT,
            version_number INTEGER NOT NULL CHECK(version_number > 0),
            decision TEXT NOT NULL CHECK(decision IN ('accepted','rejected')),
            review_note TEXT NOT NULL CHECK(length(trim(review_note)) > 0),
            reviewed_by TEXT NOT NULL CHECK(length(trim(reviewed_by)) > 0),
            reviewed_at TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(company_id,contract_id)
                REFERENCES contracts(company_id,id) ON DELETE RESTRICT,
            FOREIGN KEY(contract_id,version_number)
                REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT,
            UNIQUE(signature_id,reviewed_by)
        );
        CREATE INDEX IF NOT EXISTS ix_contract_signature_reviews_latest
            ON contract_signature_reviews(signature_id,reviewed_at,id);

        CREATE TRIGGER IF NOT EXISTS trg_contract_signature_reviews_insert_guard
        BEFORE INSERT ON contract_signature_reviews
        WHEN NOT EXISTS (
            SELECT 1
            FROM contract_signatures s
            JOIN contracts c ON c.id=s.contract_id AND c.company_id=s.company_id
            WHERE s.id=NEW.signature_id
              AND s.company_id=NEW.company_id
              AND s.contract_id=NEW.contract_id
              AND s.version_number=NEW.version_number
              AND s.recorded_by <> NEW.reviewed_by
              AND c.status='approved'
              AND c.approved_version=c.current_version
              AND c.current_version=NEW.version_number
              AND c.archive_status='active'
        )
        BEGIN
            SELECT RAISE(ABORT, 'signature review requires a different reviewer and the exact approved active version');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contract_signature_reviews_no_update
        BEFORE UPDATE ON contract_signature_reviews
        BEGIN
            SELECT RAISE(ABORT, 'contract signature reviews are immutable');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contract_signature_reviews_no_delete
        BEFORE DELETE ON contract_signature_reviews
        BEGIN
            SELECT RAISE(ABORT, 'contract signature reviews cannot be deleted');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contracts_legacy_archive_insert_guard
        BEFORE INSERT ON contracts
        WHEN NEW.status='archived'
        BEGIN
            SELECT RAISE(ABORT, 'new contracts cannot use the legacy archived lifecycle status; use archive_status after approval');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contracts_legacy_archive_update_guard
        BEFORE UPDATE OF status ON contracts
        WHEN NEW.status='archived' AND OLD.status<>'archived'
        BEGIN
            SELECT RAISE(ABORT, 'legacy status-based archive is disabled; use archive_status');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contracts_archive_approval_gate
        BEFORE UPDATE OF archive_status ON contracts
        WHEN NEW.archive_status='archived' AND OLD.archive_status<>'archived'
         AND (
            NEW.status <> 'approved'
            OR NEW.approved_version IS NULL
            OR NEW.approved_version <> NEW.current_version
         )
        BEGIN
            SELECT RAISE(ABORT, 'contract archive requires the currently approved contract version');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contracts_archive_approval_stage_gate
        BEFORE UPDATE OF archive_status ON contracts
        WHEN NEW.archive_status='archived' AND OLD.archive_status<>'archived'
         AND NEW.status='approved'
         AND NEW.approved_version IS NOT NULL
         AND NEW.approved_version=NEW.current_version
         AND (
            SELECT COUNT(*) FROM contract_approvals a
            WHERE a.contract_id=NEW.id
              AND a.version_number=NEW.current_version
              AND a.decision='approved'
         ) <> 3
        BEGIN
            SELECT RAISE(ABORT, 'contract archive requires approved legal, finance, and executive stages for the current version');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_contracts_archive_signature_gate
        BEFORE UPDATE OF archive_status ON contracts
        WHEN NEW.archive_status='archived' AND OLD.archive_status<>'archived'
         AND (
            NOT EXISTS (
                SELECT 1 FROM contract_signatures s
                WHERE s.company_id=NEW.company_id
                  AND s.contract_id=NEW.id
                  AND s.version_number=NEW.current_version
            )
            OR EXISTS (
                SELECT 1 FROM contract_signatures s
                WHERE s.company_id=NEW.company_id
                  AND s.contract_id=NEW.id
                  AND s.version_number=NEW.current_version
                  AND NOT EXISTS (
                    SELECT 1 FROM contract_signature_reviews r
                    WHERE r.signature_id=s.id
                      AND r.id=(
                        SELECT r2.id FROM contract_signature_reviews r2
                        WHERE r2.signature_id=s.id
                        ORDER BY r2.reviewed_at DESC,r2.id DESC LIMIT 1
                      )
                      AND r.decision='accepted'
                  )
            )
         )
        BEGIN
            SELECT RAISE(ABORT, 'contract cannot be archived until every current-version signature evidence item is accepted by an independent reviewer');
        END;
        """)


def _signature_for_contract(db, company_id: str, contract_id: int, *, lock: bool = False):
    query = "SELECT * FROM contracts WHERE id=? AND company_id=?" + (
        " FOR UPDATE" if is_postgres() and lock else ""
    )
    return db.execute(query, (contract_id, company_id)).fetchone()


@router.post(
    "/contracts/{contract_id}/signatures",
    response_model=SignatureEvidenceResponse,
    status_code=201,
)
def record_contract_signature_evidence(
    contract_id: int,
    payload: SignatureEvidenceCreate,
    company_id: str = Query(min_length=1, max_length=80),
    expected_current_version: int | None = Query(default=None, ge=1),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        contract = _signature_for_contract(db, company_id, contract_id, lock=True)
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
        if idempotency_key is not None and expected_current_version is None:
            raise HTTPException(
                422,
                "برای ثبت تکرارپذیر مدرک امضا، expected_current_version الزامی است",
            )

        # A keyed retry is identified by the caller's explicit version, not by
        # mutable contract state. Claim/replay before live lifecycle checks so a
        # committed registration remains recoverable after later workflow changes.
        target_version = (
            expected_current_version
            if expected_current_version is not None
            else int(contract["current_version"])
        )
        operation = "contracts.signature_evidence.record"
        fingerprint = SignatureEvidenceCreateIdempotency(
            company_id=company_id,
            contract_id=contract_id,
            expected_version=target_version,
            signer_name=payload.signer_name,
            signer_capacity=payload.signer_capacity,
            authority_reference=payload.authority_reference,
            signing_method=payload.signing_method,
            signed_at_utc=payload.signed_at.astimezone(timezone.utc).isoformat(timespec="seconds"),
            evidence_document_id=payload.evidence_document_id,
        )
        replay = _claim_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )

        if int(contract["current_version"]) != target_version:
            raise HTTPException(409, "نسخه قرارداد تغییر کرده است؛ مدرک امضا باید به نسخه جاری متصل شود")
        if contract["archive_status"] == "archived" or contract["status"] == "archived":
            raise HTTPException(409, "برای قرارداد بایگانی‌شده مدرک امضای جدید ثبت نمی‌شود")
        if contract["status"] != "approved" or contract["approved_version"] != contract["current_version"]:
            raise HTTPException(409, "ثبت مدرک امضا فقط برای نسخه جاریِ تأییدشده مجاز است")

        document = db.execute(
            """SELECT id,company_id,contract_id,version_number,object_key,
                      media_type,sha256,size_bytes
               FROM contract_documents
               WHERE id=? AND company_id=? AND contract_id=? AND version_number=?""",
            (
                payload.evidence_document_id,
                company_id,
                contract_id,
                target_version,
            ),
        ).fetchone()
        if document is None:
            raise HTTPException(404, "سند امضا برای همین شرکت، قرارداد و نسخه یافت نشد")
        if document["media_type"] not in ALLOWED_EVIDENCE_MEDIA_TYPES:
            raise HTTPException(415, "مدرک امضا باید PDF یا تصویر PNG/JPEG باشد")

        # Verify the stored encrypted object and its actual bytes, not just
        # the caller-supplied document ID or the metadata digest.
        plaintext = EncryptedDocumentStore().read(
            object_key=document["object_key"],
            company_id=company_id,
            contract_id=contract_id,
            version_number=target_version,
            document_id=payload.evidence_document_id,
        )
        actual_digest = hashlib.sha256(plaintext).hexdigest()
        if actual_digest != document["sha256"]:
            raise HTTPException(409, "هش محتوای سند با متادیتای ثبت‌شده مطابقت ندارد")

        evidence_id = uuid.uuid4().hex
        signed_at = payload.signed_at.astimezone(timezone.utc).isoformat(timespec="seconds")
        recorded_by = actor["email"] if actor else "development"
        try:
            db.execute(
                """INSERT INTO contract_signatures(
                       id,company_id,contract_id,version_number,
                       signer_name,signer_capacity,authority_reference,
                       signing_method,signed_at,evidence_document_id,evidence_sha256,
                       verification_status,recorded_by
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    evidence_id, company_id, contract_id, target_version,
                    payload.signer_name, payload.signer_capacity, payload.authority_reference,
                    payload.signing_method, signed_at, payload.evidence_document_id,
                    actual_digest, "recorded_unverified", recorded_by,
                ),
            )
        except Exception as exc:
            message = str(exc).lower()
            if "unique" in message or "duplicate key" in message:
                raise HTTPException(409, "این سند قبلاً به‌عنوان مدرک امضا ثبت شده است") from exc
            if "signature evidence" in message:
                raise HTTPException(409, "شرایط اتصال مدرک امضا به نسخه جاری برقرار نیست") from exc
            raise

        row = db.execute(
            "SELECT * FROM contract_signatures WHERE id=? AND company_id=?",
            (evidence_id, company_id),
        ).fetchone()
        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="contract_signature",
            entity_id=evidence_id,
            action="contract.signature_evidence_recorded",
            version_number=target_version,
            details={
                "contract_id": contract_id,
                "signer_name": payload.signer_name,
                "signer_capacity": payload.signer_capacity,
                "authority_reference": payload.authority_reference,
                "signing_method": payload.signing_method,
                "evidence_document_id": payload.evidence_document_id,
                "evidence_sha256": actual_digest,
                "verification_status": "recorded_unverified",
            },
        )
        result = dict(row)
        _complete_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            status_code=201,
            body=SignatureEvidenceResponse.model_validate(result),
        )
        return result


@router.get(
    "/contracts/{contract_id}/signatures",
    response_model=list[SignatureEvidenceResponse],
)
def list_contract_signature_evidence(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "manager")
        contract = db.execute(
            "SELECT id,current_version FROM contracts WHERE id=? AND company_id=?",
            (contract_id, company_id),
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
        rows = db.execute(
            """SELECT s.*, c.current_version AS current_version_number,
                      COALESCE((
                          SELECT r.decision FROM contract_signature_reviews r
                          WHERE r.signature_id=s.id
                          ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1
                      ),'pending_review') AS review_status,
                      (
                          SELECT r.reviewed_by FROM contract_signature_reviews r
                          WHERE r.signature_id=s.id
                          ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1
                      ) AS last_reviewed_by,
                      (
                          SELECT r.reviewed_at FROM contract_signature_reviews r
                          WHERE r.signature_id=s.id
                          ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1
                      ) AS last_reviewed_at,
                      (
                          SELECT r.review_note FROM contract_signature_reviews r
                          WHERE r.signature_id=s.id
                          ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1
                      ) AS review_note
               FROM contract_signatures s
               JOIN contracts c
                 ON c.id=s.contract_id AND c.company_id=s.company_id
               WHERE s.company_id=? AND s.contract_id=?
               ORDER BY s.signed_at ASC,s.created_at ASC,s.id ASC""",
            (company_id, contract_id),
        ).fetchall()
        return [dict(row) for row in rows]




def _contract_approval_decisions(db, company_id: str, contract_id: int, version_number: int) -> dict[str, str]:
    rows = db.execute(
        """SELECT a.stage,a.decision
           FROM contract_approvals a
           JOIN contracts c ON c.id=a.contract_id
           WHERE c.company_id=? AND a.contract_id=? AND a.version_number=?""",
        (company_id, contract_id, version_number),
    ).fetchall()
    return {row["stage"]: row["decision"] for row in rows}


def require_contract_approval_stages(
    db, company_id: str, contract_id: int, version_number: int
) -> None:
    """Fail closed unless every configured approval stage approved this exact version."""
    decisions = _contract_approval_decisions(db, company_id, contract_id, version_number)
    missing = [stage for stage in APPROVAL_STAGES if decisions.get(stage) != "approved"]
    if missing:
        raise HTTPException(
            409,
            "بایگانی مجاز نیست؛ تأییدهای ثبت‌شده نسخه جاری برای این مراحل ناقص است: "
            + "، ".join(missing),
        )


@router.get("/contracts/{contract_id}/archive-readiness")
def get_contract_archive_readiness(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    """Explain whether the current approved version satisfies every archive gate.

    This endpoint is advisory only: the transition endpoint and database trigger
    remain authoritative and re-check the same invariant at write time.
    """
    with connect() as db:
        authorize_company(db, actor, company_id, "manager")
        contract = db.execute(
            """SELECT id,company_id,contract_number,title,status,current_version,
                      approved_version,archive_status,archived_at,archived_by
               FROM contracts WHERE id=? AND company_id=?""",
            (contract_id, company_id),
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")

        current_version = int(contract["current_version"])
        approval_decisions = _contract_approval_decisions(
            db, company_id, contract_id, current_version
        )
        approval_stages = [
            {"stage": stage, "decision": approval_decisions.get(stage, "pending")}
            for stage in APPROVAL_STAGES
        ]
        missing_approval_stages = [
            stage for stage in APPROVAL_STAGES
            if approval_decisions.get(stage) != "approved"
        ]
        evidence_rows = db.execute(
            """SELECT s.id,s.signer_name,s.signer_capacity,s.authority_reference,
                      s.version_number,s.signed_at,s.signing_method,
                      COALESCE((
                          SELECT r.decision FROM contract_signature_reviews r
                          WHERE r.signature_id=s.id
                          ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1
                      ),'pending_review') AS review_status,
                      (
                          SELECT r.reviewed_by FROM contract_signature_reviews r
                          WHERE r.signature_id=s.id
                          ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1
                      ) AS last_reviewed_by,
                      (
                          SELECT r.review_note FROM contract_signature_reviews r
                          WHERE r.signature_id=s.id
                          ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1
                      ) AS review_note
               FROM contract_signatures s
               WHERE s.company_id=? AND s.contract_id=? AND s.version_number=?
               ORDER BY s.signed_at ASC,s.created_at ASC,s.id ASC""",
            (company_id, contract_id, current_version),
        ).fetchall()
        items = [dict(row) for row in evidence_rows]
        pending_count = sum(row["review_status"] == "pending_review" for row in items)
        rejected_count = sum(row["review_status"] == "rejected" for row in items)
        accepted_count = sum(row["review_status"] == "accepted" for row in items)

        blockers: list[dict[str, str]] = []
        if contract["archive_status"] == "archived":
            blockers.append({
                "code": "already_archived",
                "message": "این قرارداد قبلاً بایگانی شده است.",
            })
        elif contract["archive_status"] != "active":
            blockers.append({
                "code": "archive_state_not_active",
                "message": "وضعیت بایگانی قرارداد فعال نیست.",
            })
        if contract["status"] != "approved":
            blockers.append({
                "code": "contract_not_approved",
                "message": "گردش تأیید قرارداد هنوز تکمیل نشده است.",
            })
        if contract["approved_version"] is None or int(contract["approved_version"] or 0) != current_version:
            blockers.append({
                "code": "approved_version_not_current",
                "message": "نسخه جاری همان نسخه تأییدشده نیست؛ نسخه باید دوباره بررسی و تأیید شود.",
            })
        if missing_approval_stages:
            blockers.append({
                "code": "approval_stages_incomplete",
                "message": (
                    "مراحل تأیید نسخه جاری کامل نیستند: "
                    + "، ".join(missing_approval_stages)
                ),
            })
        if not items:
            blockers.append({
                "code": "signature_evidence_missing",
                "message": "برای نسخه جاری هیچ مدرک امضایی ثبت نشده است.",
            })
        if pending_count:
            blockers.append({
                "code": "signature_review_pending",
                "message": f"بررسی مستقل {pending_count} مدرک امضا هنوز انجام نشده است.",
            })
        if rejected_count:
            blockers.append({
                "code": "signature_review_rejected",
                "message": f"بررسی مستقل {rejected_count} مدرک امضا رد شده و نیازمند رسیدگی است.",
            })

        ready = not blockers
        return {
            "contract_id": int(contract["id"]),
            "company_id": contract["company_id"],
            "contract_number": contract["contract_number"],
            "title": contract["title"],
            "lifecycle_status": contract["status"],
            "archive_status": contract["archive_status"],
            "current_version": current_version,
            "approved_version": contract["approved_version"],
            "approval_stages": approval_stages,
            "missing_approval_stages": missing_approval_stages,
            "ready": ready,
            "blockers": blockers,
            "signature_count": len(items),
            "accepted_count": accepted_count,
            "pending_count": pending_count,
            "rejected_count": rejected_count,
            "signature_evidence": items,
            "archived_at": contract["archived_at"],
            "archived_by": contract["archived_by"],
        }

def require_contract_signature_approval(
    db, company_id: str, contract_id: int, version_number: int
) -> None:
    """Fail closed unless every current-version evidence item has a latest accepted review."""
    rows = db.execute(
        """SELECT s.id,
                  COALESCE((
                      SELECT r.decision FROM contract_signature_reviews r
                      WHERE r.signature_id=s.id
                      ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1
                  ),'pending_review') AS review_status
           FROM contract_signatures s
           WHERE s.company_id=? AND s.contract_id=? AND s.version_number=?
           ORDER BY s.id""",
        (company_id, contract_id, version_number),
    ).fetchall()
    if not rows or any(row["review_status"] != "accepted" for row in rows):
        raise HTTPException(
            409,
            "بایگانی مجاز نیست؛ برای نسخه جاری باید شواهد امضا ثبت و آخرین بررسی مستقل همه آن‌ها پذیرفته شده باشد",
        )


@router.post(
    "/contracts/{contract_id}/signatures/{evidence_id}/review",
    response_model=SignatureEvidenceResponse,
)
def review_contract_signature_evidence(
    contract_id: int,
    evidence_id: str,
    payload: SignatureEvidenceReview,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] = Depends(require_actor),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        contract = _signature_for_contract(db, company_id, contract_id, lock=True)
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")

        # Look up immutable evidence independently of the current contract version.
        # This permits a committed request to be replayed even after a later version
        # is created or the contract is subsequently archived.
        evidence = db.execute(
            """SELECT * FROM contract_signatures
               WHERE id=? AND company_id=? AND contract_id=?""",
            (evidence_id, company_id, contract_id),
        ).fetchone()
        if evidence is None:
            raise HTTPException(404, "مدرک امضا برای این قرارداد یافت نشد")
        reviewer = str(actor["email"]).strip().lower()
        operation = "contracts.signature_evidence.review"
        fingerprint = SignatureEvidenceReviewIdempotency(
            company_id=company_id,
            contract_id=contract_id,
            evidence_id=evidence_id,
            evidence_version=int(evidence["version_number"]),
            reviewer=reviewer,
            decision=payload.decision,
            review_note=payload.review_note,
        )
        replay = _claim_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )

        # Lifecycle and independence checks happen after the replay check. The
        # exact same committed request must remain replayable after downstream
        # state changes, while a new key must still satisfy every live guard.
        if contract["archive_status"] == "archived" or contract["status"] == "archived":
            raise HTTPException(409, "برای قرارداد بایگانی‌شده بررسی مدرک امضا مجاز نیست")
        if (
            contract["status"] != "approved"
            or contract["approved_version"] != contract["current_version"]
            or int(evidence["version_number"]) != int(contract["current_version"])
        ):
            raise HTTPException(409, "بررسی مدرک فقط برای نسخه جاریِ تأییدشده مجاز است")
        if reviewer == str(evidence["recorded_by"]).strip().lower():
            raise HTTPException(409, "ثبت‌کننده مدرک نمی‌تواند بررسی‌کننده همان مدرک باشد")
        review_id = uuid.uuid4().hex
        reviewed_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        try:
            db.execute(
                """INSERT INTO contract_signature_reviews(
                       id,company_id,contract_id,signature_id,version_number,
                       decision,review_note,reviewed_by,reviewed_at
                   ) VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    review_id, company_id, contract_id, evidence_id,
                    contract["current_version"], payload.decision,
                    payload.review_note, reviewer, reviewed_at,
                ),
            )
        except Exception as exc:
            message = str(exc).lower()
            if "unique" in message or "duplicate key" in message:
                raise HTTPException(409, "این کاربر قبلاً مدرک امضا را بررسی کرده است") from exc
            if "signature review" in message:
                raise HTTPException(409, "شرایط بررسی مستقل یا اتصال مدرک به نسخه جاری برقرار نیست") from exc
            raise

        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="contract_signature",
            entity_id=evidence_id,
            action="contract.signature_evidence_reviewed",
            version_number=contract["current_version"],
            details={
                "contract_id": contract_id,
                "review_id": review_id,
                "decision": payload.decision,
                "review_note": payload.review_note,
                "reviewed_by": reviewer,
            },
        )
        row = db.execute(
            """SELECT s.*,
                      r.decision AS review_status,
                      r.reviewed_by AS last_reviewed_by,
                      r.reviewed_at AS last_reviewed_at,
                      r.review_note AS review_note
               FROM contract_signatures s
               JOIN contract_signature_reviews r ON r.id=?
               WHERE s.id=? AND s.company_id=? AND s.contract_id=?""",
            (review_id, evidence_id, company_id, contract_id),
        ).fetchone()
        result = dict(row)
        _complete_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            status_code=200,
            body=SignatureEvidenceResponse.model_validate(result),
        )
        return result

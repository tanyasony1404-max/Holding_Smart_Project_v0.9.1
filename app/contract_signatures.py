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

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator

from .auth import authorize_company, current_actor_optional
from .audit import write_audit
from .database import connect, is_postgres
from .documents import EncryptedDocumentStore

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


class SignatureEvidenceResponse(BaseModel):
    id: str
    company_id: str
    contract_id: int
    version_number: int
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
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        contract = _signature_for_contract(db, company_id, contract_id, lock=True)
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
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
                contract["current_version"],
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
            version_number=contract["current_version"],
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
                    evidence_id, company_id, contract_id, contract["current_version"],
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
            version_number=contract["current_version"],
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
        return dict(row)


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
            "SELECT id FROM contracts WHERE id=? AND company_id=?",
            (contract_id, company_id),
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
        rows = db.execute(
            """SELECT * FROM contract_signatures
               WHERE company_id=? AND contract_id=?
               ORDER BY signed_at ASC,created_at ASC,id ASC""",
            (company_id, contract_id),
        ).fetchall()
        return [dict(row) for row in rows]

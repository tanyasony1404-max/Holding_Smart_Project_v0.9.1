"""Encrypted contract document storage and company-scoped document APIs."""
from __future__ import annotations

import base64
import hashlib
import os
import re
import tempfile
import uuid
from pathlib import Path
from urllib.parse import quote

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response

from .audit import write_audit
from .auth import authorize_company, current_actor_optional
from .database import connect, is_postgres

router = APIRouter(prefix="/api", tags=["contract-documents"])

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
MAGIC = b"HSDOC1"
MIME_BY_EXTENSION = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        b"PK\x03\x04",
    ),
    ".xlsx": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        b"PK\x03\x04",
    ),
}


def initialize_documents() -> None:
    if is_postgres():
        return
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS contract_documents (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            contract_id INTEGER NOT NULL REFERENCES contracts(id) ON DELETE RESTRICT,
            version_number INTEGER NOT NULL,
            object_key TEXT NOT NULL UNIQUE,
            original_filename TEXT NOT NULL,
            media_type TEXT NOT NULL,
            size_bytes INTEGER NOT NULL CHECK(size_bytes > 0),
            sha256 TEXT NOT NULL,
            uploaded_by TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(contract_id,version_number)
                REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT
        );
        CREATE INDEX IF NOT EXISTS ix_contract_documents_company_contract
            ON contract_documents(company_id,contract_id,version_number,created_at);
        CREATE TRIGGER IF NOT EXISTS trg_contract_documents_insert_guard
        BEFORE INSERT ON contract_documents
        WHEN
            (SELECT archive_status FROM contracts WHERE id=NEW.contract_id) = 'archived'
            OR (SELECT status FROM contracts WHERE id=NEW.contract_id) = 'archived'
            OR (SELECT current_version FROM contracts WHERE id=NEW.contract_id) != NEW.version_number
        BEGIN
            SELECT RAISE(ABORT, 'documents can only be attached to the current unarchived contract version');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_contract_documents_no_update
        BEFORE UPDATE ON contract_documents
        BEGIN
            SELECT RAISE(ABORT, 'contract document metadata is immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_contract_documents_no_delete
        BEFORE DELETE ON contract_documents
        BEGIN
            SELECT RAISE(ABORT, 'contract document metadata is immutable');
        END;
        """)


def _document_key() -> bytes:
    value = os.getenv("HOLDING_SMART_DOCUMENT_KEY", "").strip()
    if not value:
        raise HTTPException(503, "کلید رمزنگاری اسناد در تنظیمات سرویس موجود نیست")
    try:
        # Windows portable installs historically wrote unpadded base64url keys.
        # Restore the required RFC 4648 padding before strict decoding so both
        # existing local installations and standard padded environment values work.
        encoded = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", encoded):
            raise ValueError("Document key must be base64url encoded.")
        unpadded = encoded.rstrip("=")
        if len(unpadded) % 4 == 1:
            raise ValueError("Invalid base64url length.")
        normalized = unpadded + ("=" * (-len(unpadded) % 4))
        key = base64.b64decode(
            normalized.encode("ascii"), altchars=b"-_", validate=True
        )
    except (ValueError, UnicodeEncodeError) as exc:
        raise HTTPException(503, "کلید رمزنگاری اسناد معتبر نیست") from exc
    if len(key) != 32:
        raise HTTPException(503, "کلید رمزنگاری اسناد باید دقیقاً ۳۲ بایت باشد")
    return key


def _document_root() -> Path:
    configured = os.getenv("HOLDING_SMART_DOCUMENT_ROOT", "").strip()
    root = Path(configured or ".local_documents").expanduser()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink():
        raise HTTPException(500, "مسیر ذخیره‌سازی اسناد ناامن است")
    return root.resolve()


def _safe_original_name(value: str | None) -> str:
    name = (value or "document").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable() and ch not in "\r\n\t")
    name = name.strip(" .")
    return (name or "document")[:200]


def _detect_media_type(filename: str, supplied_type: str | None, data: bytes) -> str:
    expected = MIME_BY_EXTENSION.get(Path(filename).suffix.lower())
    if expected is None:
        raise HTTPException(415, "پسوند فایل مجاز نیست")
    media_type, signature = expected
    if not data.startswith(signature):
        raise HTTPException(415, "ساختار محتوای فایل با پسوند آن مطابقت ندارد")
    if supplied_type and supplied_type not in (media_type, "application/octet-stream"):
        raise HTTPException(415, "نوع محتوای اعلام‌شده با فایل مطابقت ندارد")
    return media_type


class EncryptedDocumentStore:
    """AES-256-GCM file store; names and paths are server-generated."""

    def __init__(self) -> None:
        self._key = _document_key()
        self._root = _document_root()

    @staticmethod
    def _associated_data(company_id: str, contract_id: int, version_number: int, document_id: str) -> bytes:
        return f"{company_id}:{contract_id}:{version_number}:{document_id}".encode("utf-8")

    def _path(self, object_key: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{2}/[a-f0-9]{32}\.enc", object_key):
            raise HTTPException(500, "مسیر سند ذخیره‌شده معتبر نیست")
        target = self._root / object_key
        if target.is_symlink():
            raise HTTPException(500, "مسیر فایل سند ناامن است")
        resolved = target.resolve()
        try:
            resolved.relative_to(self._root)
        except ValueError as exc:
            raise HTTPException(500, "مسیر سند از محدوده ذخیره‌سازی خارج شده است") from exc
        return resolved

    def write(
        self,
        *,
        object_key: str,
        company_id: str,
        contract_id: int,
        version_number: int,
        document_id: str,
        plaintext: bytes,
    ) -> None:
        target = self._path(object_key)
        folder = target.parent
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        if folder.is_symlink():
            raise HTTPException(500, "مسیر پوشه اسناد ناامن است")
        nonce = os.urandom(12)
        aad = self._associated_data(company_id, contract_id, version_number, document_id)
        encrypted = MAGIC + nonce + AESGCM(self._key).encrypt(nonce, plaintext, aad)
        temp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", prefix=".upload-", suffix=".tmp", dir=folder, delete=False
            ) as handle:
                temp_name = handle.name
                handle.write(encrypted)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.chmod(temp_name, 0o600)
            except OSError:
                # Windows ACLs are managed by the deployment directory permissions.
                pass
            os.replace(temp_name, target)
            temp_name = None
        finally:
            if temp_name:
                try:
                    os.unlink(temp_name)
                except FileNotFoundError:
                    pass

    def read(
        self,
        *,
        object_key: str,
        company_id: str,
        contract_id: int,
        version_number: int,
        document_id: str,
    ) -> bytes:
        path = self._path(object_key)
        try:
            encrypted = path.read_bytes()
        except FileNotFoundError as exc:
            raise HTTPException(404, "فایل سند در مخزن پیدا نشد") from exc
        if len(encrypted) < len(MAGIC) + 12 + 16 or not encrypted.startswith(MAGIC):
            raise HTTPException(500, "ساختار فایل رمز‌شده معتبر نیست")
        nonce = encrypted[len(MAGIC):len(MAGIC) + 12]
        ciphertext = encrypted[len(MAGIC) + 12:]
        aad = self._associated_data(company_id, contract_id, version_number, document_id)
        try:
            return AESGCM(self._key).decrypt(nonce, ciphertext, aad)
        except Exception as exc:
            raise HTTPException(500, "اعتبارسنجی رمزنگاری فایل ناموفق بود") from exc

    def remove(self, object_key: str) -> None:
        try:
            self._path(object_key).unlink()
        except FileNotFoundError:
            pass


@router.post("/contracts/{contract_id}/documents", status_code=201)
async def upload_contract_document(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    file: UploadFile = File(...),
    actor: dict | None = Depends(current_actor_optional),
):
    filename = _safe_original_name(file.filename)
    data = await file.read(MAX_DOCUMENT_BYTES + 1)
    if not data:
        raise HTTPException(422, "فایل خالی قابل بارگذاری نیست")
    if len(data) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, "حداکثر حجم مجاز هر سند ۱۰ مگابایت است")
    media_type = _detect_media_type(filename, file.content_type, data)
    store = EncryptedDocumentStore()

    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        contract = db.execute(
            "SELECT id,status,archive_status,current_version FROM contracts WHERE id=? AND company_id=?",
            (contract_id, company_id),
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
        if contract["archive_status"] == "archived" or contract["status"] == "archived":
            raise HTTPException(409, "برای قرارداد بایگانی‌شده نمی‌توان سند جدید افزود")

        document_id = uuid.uuid4().hex
        object_key = f"{document_id[:2]}/{document_id}.enc"
        digest = hashlib.sha256(data).hexdigest()
        uploaded_by = actor["email"] if actor else "development"
        store.write(
            object_key=object_key,
            company_id=company_id,
            contract_id=contract_id,
            version_number=contract["current_version"],
            document_id=document_id,
            plaintext=data,
        )
        try:
            db.execute(
                """INSERT INTO contract_documents(
                       id,company_id,contract_id,version_number,object_key,
                       original_filename,media_type,size_bytes,sha256,uploaded_by
                   ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    document_id, company_id, contract_id, contract["current_version"],
                    object_key, filename, media_type, len(data), digest, uploaded_by,
                ),
            )
            write_audit(
                db, company_id=company_id, actor=actor,
                entity_type="contract_document", entity_id=document_id,
                action="contract.document_uploaded",
                version_number=contract["current_version"],
                details={
                    "contract_id": contract_id,
                    "filename": filename,
                    "size_bytes": len(data),
                    "sha256": digest,
                },
            )
            row = db.execute(
                """SELECT id,company_id,contract_id,version_number,original_filename,
                          media_type,size_bytes,sha256,uploaded_by,created_at
                   FROM contract_documents WHERE id=?""",
                (document_id,),
            ).fetchone()
            return dict(row)
        except Exception:
            store.remove(object_key)
            raise


@router.get("/contracts/{contract_id}/documents")
def list_contract_documents(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        contract = db.execute(
            "SELECT id FROM contracts WHERE id=? AND company_id=?",
            (contract_id, company_id),
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
        rows = db.execute(
            """SELECT id,company_id,contract_id,version_number,original_filename,
                      media_type,size_bytes,sha256,uploaded_by,created_at
               FROM contract_documents
               WHERE contract_id=? AND company_id=?
               ORDER BY version_number DESC,created_at DESC,id DESC""",
            (contract_id, company_id),
        ).fetchall()
        return [dict(row) for row in rows]


@router.get("/contracts/{contract_id}/documents/{document_id}/download")
def download_contract_document(
    contract_id: int,
    document_id: str,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        row = db.execute(
            """SELECT * FROM contract_documents
               WHERE id=? AND contract_id=? AND company_id=?""",
            (document_id, contract_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "سند قرارداد یافت نشد")
        store = EncryptedDocumentStore()
        plaintext = store.read(
            object_key=row["object_key"],
            company_id=company_id,
            contract_id=contract_id,
            version_number=row["version_number"],
            document_id=document_id,
        )
        if not hashlib.sha256(plaintext).hexdigest() == row["sha256"]:
            raise HTTPException(500, "هش فایل با اطلاعات ثبت‌شده مطابقت ندارد")
        filename = quote(row["original_filename"], safe="")
        return Response(
            content=plaintext,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
        )

"""Encrypted contract document storage and company-scoped document APIs."""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import logging
import lzma
import os
import posixpath
import re
import stat
import tempfile
import time
import unicodedata
import uuid
import zipfile
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from .malware_scan import MalwareDetected, MalwareScannerUnavailable, scan_bytes

from .audit import write_audit, write_audit_fail_closed
from .auth import (
    authorize_company,
    authorize_document_reconciliation,
    authorize_document_write_worker,
    current_actor_optional,
)
from .database import connect, is_postgres
from .schemas import ContractMetadata
from .document_generation import (
    TemplateRenderError,
    inspect_template_placeholders,
    render_contract_docx,
    template_context,
)
from .pdf_generation import PdfTextShapingDependencyError, render_contract_pdf
from .document_write_intents import (
    DocumentWriteIntentError,
    IdempotencyFingerprintMismatch,
    InvalidDocumentWriteIntentTransition,
    claim_document_write_intent,
    create_or_get_document_write_intent,
    document_request_fingerprint,
    get_document_write_intent,
    transition_document_write_intent,
)

router = APIRouter(prefix="/api", tags=["contract-documents"])

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
MAX_BATCH_DOCUMENTS = 20
MAX_BATCH_DOCUMENT_BYTES = 50 * 1024 * 1024
MAX_DOCUMENT_ARCHIVE_BYTES = 50 * 1024 * 1024
MAX_DOCUMENT_ARCHIVE_ENTRIES = 100
MAX_DOCUMENT_ARCHIVE_RATIO = 200
MAX_OFFICE_PACKAGE_ENTRIES = 4096
MAX_OFFICE_PACKAGE_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_OFFICE_PACKAGE_PART_BYTES = 32 * 1024 * 1024
MAX_OFFICE_XML_BYTES = 4 * 1024 * 1024
LOGGER = logging.getLogger(__name__)


class DocumentScanAuditUnavailable(RuntimeError):
    """The security event for a blocked document could not be durably recorded."""


def _record_document_scan_audit(
    *,
    company_id: str,
    actor: dict | None,
    filename: str,
    data: bytes,
    action: str,
    disposition: str,
    detection: str | None = None,
) -> None:
    """Append a tenant-scoped security event without retaining uploaded bytes.

    A malware rejection is not reported as fully handled unless its security
    event commits. The caller must fail closed when the audit store is unavailable.
    """
    digest = hashlib.sha256(data).hexdigest()
    details = {
        "filename": _safe_original_name(filename),
        "sha256": digest,
        "size_bytes": len(data),
        "disposition": disposition,
        "payload_retained": False,
    }
    if detection:
        # Do not let an untrusted daemon response inject controls or huge strings
        # into the append-only audit record.
        details["detection"] = "".join(
            char for char in detection[:200] if char.isprintable()
        )
    try:
        with connect() as db:
            authorize_company(db, actor, company_id, "specialist")
            write_audit(
                db,
                company_id=company_id,
                actor=actor,
                entity_type="document_upload_attempt",
                entity_id=digest,
                action=action,
                details=details,
            )
    except Exception as exc:
        # Never claim an event was recorded when the transaction did not commit.
        # The caller still blocks the payload, but returns a distinct 503 so an
        # operator can investigate the missing audit evidence.
        LOGGER.exception("Document malware-scan audit append failed for sha256=%s", digest)
        raise DocumentScanAuditUnavailable(
            "document scan security audit could not be committed"
        ) from exc


def _scan_document_upload(
    *, company_id: str, actor: dict | None, filename: str, data: bytes
) -> str:
    """Scan before write-intent creation; infected bytes are rejected, not retained."""
    # Resolve tenant authorization before contacting the scanner so an
    # unauthorised caller cannot use this endpoint as a scanner oracle.
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
    try:
        result = scan_bytes(data, filename=filename)
        return result.status
    except MalwareDetected as exc:
        try:
            _record_document_scan_audit(
                company_id=company_id,
                actor=actor,
                filename=filename,
                data=data,
                action="contract.document_upload_blocked_malware",
                disposition="blocked_and_discarded",
                detection=exc.signature,
            )
        except DocumentScanAuditUnavailable as audit_exc:
            raise HTTPException(
                503,
                "بدافزار شناسایی شد و فایل ذخیره نشد، اما ثبت رخداد امنیتی در دسترس نیست؛ بررسی مسئول سامانه لازم است.",
            ) from audit_exc
        raise HTTPException(
            422,
            "فایل به‌عنوان بدافزار شناسایی شد؛ فایل ذخیره نشد و رویداد امنیتی ثبت شد.",
        ) from exc
    except MalwareScannerUnavailable as exc:
        try:
            _record_document_scan_audit(
                company_id=company_id,
                actor=actor,
                filename=filename,
                data=data,
                action="contract.document_scan_unavailable",
                disposition="blocked_scanner_unavailable",
            )
        except DocumentScanAuditUnavailable as audit_exc:
            raise HTTPException(
                503,
                "سرویس اسکن و ثبت رخداد امنیتی در دسترس نیست؛ فایل ذخیره نشد و بررسی مسئول سامانه لازم است.",
            ) from audit_exc
        raise HTTPException(
            503,
            "سرویس اسکن امنیتی فایل در دسترس نیست؛ فایل ثبت نشد. پس از برقراری اسکنر دوباره تلاش کنید.",
        ) from exc


def _scan_generated_document(
    *, company_id: str, actor: dict | None, filename: str, data: bytes
) -> str:
    """Synchronous equivalent for generated DOCX/PDF routes."""
    return _scan_document_upload(
        company_id=company_id, actor=actor, filename=filename, data=data
    )


def _contract_context_from_version_snapshot(contract: dict[str, Any]) -> dict[str, Any]:
    """Build document values from the immutable metadata pinned to this version.

    The live contracts row still supplies stable identity fields such as company,
    contract number and creation timestamp. Mutable business metadata comes only
    from this version's validated snapshot; title is pinned separately in
    title_snapshot. Unknown/legacy snapshots are never reconstructed from live data.
    """
    raw_snapshot = contract.get("metadata_snapshot_json")
    try:
        snapshot = json.loads(raw_snapshot) if isinstance(raw_snapshot, str) else None
    except (TypeError, ValueError):
        snapshot = None

    expected_fields = set(ContractMetadata.model_fields)
    if not isinstance(snapshot, dict) or set(snapshot) != expected_fields:
        raise HTTPException(
            409,
            "Snapshot فراداده این نسخه وجود ندارد یا کامل نیست؛ برای تولید سند، پس از بازبینی اطلاعات یک نسخه جدید از پیش‌نویس ایجاد کنید",
        )

    try:
        metadata = ContractMetadata.model_validate(snapshot)
    except ValueError as exc:
        raise HTTPException(
            409,
            "Snapshot فراداده این نسخه معتبر نیست؛ پیش از تولید سند، اطلاعات را بازبینی و در یک نسخه جدید ثبت کنید",
        ) from exc

    context = dict(contract)
    context.update(metadata.model_dump(mode="python"))
    context["title"] = contract["title_snapshot"]
    return context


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
        CREATE TABLE IF NOT EXISTS document_write_intents (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            contract_id INTEGER NOT NULL,
            version_number INTEGER NOT NULL CHECK(version_number > 0),
            document_id TEXT NOT NULL UNIQUE,
            object_key TEXT NOT NULL UNIQUE,
            operation_kind TEXT NOT NULL CHECK(
                operation_kind IN ('upload','generate_docx','generate_pdf')
            ),
            idempotency_key TEXT CHECK(
                idempotency_key IS NULL OR length(idempotency_key) BETWEEN 16 AND 128
            ),
            request_fingerprint TEXT NOT NULL CHECK(length(request_fingerprint)=64),
            plaintext_sha256 TEXT NOT NULL CHECK(length(plaintext_sha256)=64),
            ciphertext_sha256 TEXT CHECK(
                ciphertext_sha256 IS NULL OR length(ciphertext_sha256)=64
            ),
            size_bytes INTEGER NOT NULL CHECK(size_bytes > 0 AND size_bytes <= 10485760),
            media_type TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            created_by TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'PREPARED' CHECK(state IN (
                'PREPARED','OBJECT_WRITTEN','COMMITTED',
                'CLEANUP_PENDING','QUARANTINED','FAILED'
            )),
            lease_owner TEXT,
            lease_expires_at TEXT,
            attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count >= 0),
            next_attempt_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_error_code TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            committed_at TEXT,
            FOREIGN KEY(contract_id,version_number)
                REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT,
            UNIQUE(company_id,created_by,operation_kind,idempotency_key),
            CHECK(state NOT IN ('OBJECT_WRITTEN','COMMITTED') OR ciphertext_sha256 IS NOT NULL),
            CHECK((state='COMMITTED' AND committed_at IS NOT NULL)
                OR (state<>'COMMITTED' AND committed_at IS NULL))
        );
        CREATE INDEX IF NOT EXISTS ix_document_write_intents_pending
            ON document_write_intents(state,next_attempt_at,created_at);
        CREATE INDEX IF NOT EXISTS ix_document_write_intents_company_contract
            ON document_write_intents(company_id,contract_id,created_at DESC);
        CREATE TRIGGER IF NOT EXISTS trg_document_write_intents_state_guard
        BEFORE UPDATE OF state ON document_write_intents
        WHEN NOT (
            OLD.state = NEW.state
            OR (OLD.state='PREPARED' AND NEW.state IN (
                'OBJECT_WRITTEN','CLEANUP_PENDING','QUARANTINED','FAILED'
            ))
            OR (OLD.state='OBJECT_WRITTEN' AND NEW.state IN (
                'COMMITTED','CLEANUP_PENDING','QUARANTINED','FAILED'
            ))
            OR (OLD.state='CLEANUP_PENDING' AND NEW.state IN ('FAILED','QUARANTINED'))
        )
        BEGIN
            SELECT RAISE(ABORT, 'invalid document write intent state transition');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_document_write_intents_identity_guard
        BEFORE UPDATE ON document_write_intents
        WHEN
            OLD.id IS NOT NEW.id
            OR OLD.company_id IS NOT NEW.company_id
            OR OLD.contract_id IS NOT NEW.contract_id
            OR OLD.version_number IS NOT NEW.version_number
            OR OLD.document_id IS NOT NEW.document_id
            OR OLD.object_key IS NOT NEW.object_key
            OR OLD.operation_kind IS NOT NEW.operation_kind
            OR OLD.idempotency_key IS NOT NEW.idempotency_key
            OR OLD.request_fingerprint IS NOT NEW.request_fingerprint
            OR OLD.plaintext_sha256 IS NOT NEW.plaintext_sha256
            OR OLD.size_bytes IS NOT NEW.size_bytes
            OR OLD.media_type IS NOT NEW.media_type
            OR OLD.original_filename IS NOT NEW.original_filename
            OR OLD.created_by IS NOT NEW.created_by
            OR OLD.created_at IS NOT NEW.created_at
            OR (OLD.ciphertext_sha256 IS NOT NULL
                AND OLD.ciphertext_sha256 IS NOT NEW.ciphertext_sha256)
            OR (OLD.committed_at IS NOT NULL
                AND OLD.committed_at IS NOT NEW.committed_at)
            OR NEW.attempt_count < OLD.attempt_count
        BEGIN
            SELECT RAISE(ABORT, 'document write intent identity is immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_document_write_intents_no_delete
        BEFORE DELETE ON document_write_intents
        BEGIN
            SELECT RAISE(ABORT, 'document write intent history is immutable');
        END;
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
            intent_id TEXT REFERENCES document_write_intents(id) ON DELETE RESTRICT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(contract_id,version_number)
                REFERENCES contract_versions(contract_id,version_number) ON DELETE RESTRICT
        );
        CREATE INDEX IF NOT EXISTS ix_contract_documents_company_contract
            ON contract_documents(company_id,contract_id,version_number,created_at);
        CREATE INDEX IF NOT EXISTS ix_contract_documents_company_sha_created
            ON contract_documents(company_id,sha256,created_at DESC,id DESC);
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
        # Existing local databases predate the intent ledger. Keep their document
        # metadata readable and add a nullable linkage without rewriting history.
        document_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(contract_documents)")
        }
        if "intent_id" not in document_columns:
            db.execute("ALTER TABLE contract_documents ADD COLUMN intent_id TEXT")
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_contract_documents_intent_id "
            "ON contract_documents(intent_id) WHERE intent_id IS NOT NULL"
        )
        db.executescript("""
        CREATE TRIGGER IF NOT EXISTS trg_contract_documents_intent_match
        BEFORE INSERT ON contract_documents
        WHEN NEW.intent_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM document_write_intents i
            WHERE i.id=NEW.intent_id
              AND i.company_id=NEW.company_id
              AND i.contract_id=NEW.contract_id
              AND i.version_number=NEW.version_number
              AND i.document_id=NEW.id
              AND i.object_key=NEW.object_key
              AND i.state='OBJECT_WRITTEN'
        )
        BEGIN
            SELECT RAISE(ABORT, 'document metadata must reference a matching OBJECT_WRITTEN intent');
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


_ARCHIVE_PREVIEW_TTL_SECONDS = 15 * 60


def _archive_preview_signing_key() -> bytes:
    """Derive a purpose-specific key for short-lived ZIP preflight attestations."""
    return hmac.new(
        _document_key(),
        b"holding-smart/archive-preview/signing-key/v1",
        hashlib.sha256,
    ).digest()


def _create_archive_preview_token(
    *,
    company_id: str,
    contract_id: int,
    version_number: int,
    filename: str,
    archive_sha256: str,
    archive_size_bytes: int,
    idempotency_key: str,
    actor_user_id: int | None,
) -> str:
    issued_at = int(time.time())
    payload = {
        "v": 1,
        "company_id": company_id,
        "contract_id": int(contract_id),
        "version_number": int(version_number),
        "filename": filename,
        "archive_sha256": archive_sha256,
        "archive_size_bytes": int(archive_size_bytes),
        "idempotency_key_sha256": hashlib.sha256(
            idempotency_key.encode("utf-8")
        ).hexdigest(),
        "actor_user_id": int(actor_user_id) if actor_user_id is not None else None,
        "issued_at": issued_at,
        "expires_at": issued_at + _ARCHIVE_PREVIEW_TTL_SECONDS,
    }
    payload_bytes = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    payload_part = base64.urlsafe_b64encode(payload_bytes).rstrip(b"=").decode("ascii")
    signed_message = b"holding-smart/archive-preview/token/v1." + payload_part.encode("ascii")
    signature = hmac.new(
        _archive_preview_signing_key(), signed_message, hashlib.sha256
    ).digest()
    signature_part = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
    return payload_part + "." + signature_part


def _decode_canonical_base64url(value: str) -> bytes:
    """Decode an unpadded Base64URL token component without accepting aliases.

    RFC 4648 permits unused low bits in the final encoded character only when
    they are zero. Re-encoding the decoded bytes enforces that canonical form;
    otherwise distinct token strings could authenticate as the same signature.
    """
    if not value or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("Malformed preview token encoding")
    padded = value + ("=" * (-len(value) % 4))
    decoded = base64.b64decode(
        padded.encode("ascii"), altchars=b"-_", validate=True
    )
    canonical = base64.urlsafe_b64encode(decoded).rstrip(b"=").decode("ascii")
    if not hmac.compare_digest(canonical, value):
        raise ValueError("Non-canonical preview token encoding")
    return decoded


def _verify_archive_preview_token(
    token: str | None,
    *,
    company_id: str,
    contract_id: int,
    version_number: int,
    filename: str,
    archive_sha256: str,
    archive_size_bytes: int,
    idempotency_key: str,
    actor_user_id: int | None,
) -> None:
    """Require a valid, recent preview bound to this exact tenant/file/request."""
    if not token:
        raise HTTPException(
            428,
            "ابتدا پیش‌بررسی بسته ZIP را انجام دهید و توکن همان پیش‌بررسی را برای تأیید ارسال کنید",
        )
    try:
        if len(token) > 4096 or token.count(".") != 1:
            raise ValueError("Malformed preview token")
        payload_part, signature_part = token.split(".", 1)
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]+", payload_part)
            or not re.fullmatch(r"[A-Za-z0-9_-]+", signature_part)
        ):
            raise ValueError("Malformed preview token encoding")
        payload_bytes = _decode_canonical_base64url(payload_part)
        supplied_signature = _decode_canonical_base64url(signature_part)
        signed_message = b"holding-smart/archive-preview/token/v1." + payload_part.encode("ascii")
        expected_signature = hmac.new(
            _archive_preview_signing_key(), signed_message, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(supplied_signature, expected_signature):
            raise ValueError("Invalid preview signature")
        payload = json.loads(payload_bytes.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Invalid preview payload")
        issued_at = int(payload.get("issued_at", 0))
        expires_at = int(payload.get("expires_at", 0))
        now = int(time.time())
        if (
            payload.get("v") != 1
            or expires_at - issued_at != _ARCHIVE_PREVIEW_TTL_SECONDS
            or issued_at > now + 60
            or expires_at <= now
        ):
            raise ValueError("Expired or invalid preview token")
        expected = {
            "company_id": company_id,
            "contract_id": int(contract_id),
            "version_number": int(version_number),
            "filename": filename,
            "archive_sha256": archive_sha256,
            "archive_size_bytes": int(archive_size_bytes),
            "idempotency_key_sha256": hashlib.sha256(
                idempotency_key.encode("utf-8")
            ).hexdigest(),
            "actor_user_id": int(actor_user_id) if actor_user_id is not None else None,
        }
        if any(payload.get(key) != value for key, value in expected.items()):
            raise ValueError("Preview does not match the confirmed archive")
    except HTTPException:
        raise
    except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            409,
            "پیش‌بررسی ZIP نامعتبر، منقضی یا متعلق به فایل/قرارداد/درخواست دیگری است؛ پیش‌بررسی را دوباره اجرا کنید",
        ) from exc


def _document_root() -> Path:
    configured = os.getenv("HOLDING_SMART_DOCUMENT_ROOT", "").strip()
    root = Path(configured or ".local_documents").expanduser()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink():
        raise HTTPException(500, "مسیر ذخیره‌سازی اسناد ناامن است")
    return root.resolve()


def _safe_original_name(value: str | None) -> str:
    name = (value or "document").replace("\\", "/").split("/")[-1]
    name = "".join(
        ch
        for ch in name
        if ch.isprintable()
        and ch not in "\r\n\t"
        and unicodedata.category(ch) not in {"Cc", "Cf", "Cs"}
    )
    name = name.strip(" .")
    return (name or "document")[:200]



def _validate_office_package(data: bytes, *, extension: str) -> None:
    """Validate the OOXML package envelope before accepting DOCX/XLSX uploads.

    A generic ZIP local-file header is not evidence that a file is an Office
    document. Bound the central directory, reject unsafe/duplicate/encrypted
    entries and active-content payloads, then verify content types and the root
    officeDocument relationship.
    """
    if extension == ".docx":
        main_part = "word/document.xml"
        expected_main_root = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document"
        expected_content_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
        )
    elif extension == ".xlsx":
        main_part = "xl/workbook.xml"
        expected_main_root = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}workbook"
        expected_content_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
        )
    else:
        return

    expected_relationship_root = (
        "{http://schemas.openxmlformats.org/package/2006/relationships}Relationships"
    )
    expected_content_types_root = (
        "{http://schemas.openxmlformats.org/package/2006/content-types}Types"
    )
    office_relationship_type = (
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
    )

    def reject() -> None:
        raise HTTPException(
            415,
            "ساختار بسته Office معتبر نیست یا شامل محتوای فعال/ماکرو است",
        )

    try:
        with zipfile.ZipFile(io.BytesIO(data), mode="r") as package:
            entries = package.infolist()
            if not entries or len(entries) > MAX_OFFICE_PACKAGE_ENTRIES:
                reject()

            names: set[str] = set()
            casefold_names: set[str] = set()
            total_uncompressed = 0
            for info in entries:
                name = info.filename
                parts = name.rstrip("/").split("/")
                mode = (info.external_attr >> 16) & 0xFFFF
                if (
                    not name
                    or name in names
                    or name.casefold() in casefold_names
                    or name.startswith(("/", "\\"))
                    or "\\" in name
                    or "\x00" in name
                    or any(part in {"", ".", ".."} for part in parts)
                    or (info.flag_bits & 0x1)
                    or stat.S_ISLNK(mode)
                    or info.file_size < 0
                    or info.file_size > MAX_OFFICE_PACKAGE_PART_BYTES
                    or info.compress_size < 0
                ):
                    reject()
                names.add(name)
                casefold_names.add(name.casefold())
                total_uncompressed += int(info.file_size)
                if total_uncompressed > MAX_OFFICE_PACKAGE_UNCOMPRESSED_BYTES:
                    reject()
                if info.file_size and (
                    info.compress_size <= 0
                    or info.file_size / max(info.compress_size, 1) > MAX_DOCUMENT_ARCHIVE_RATIO
                ):
                    reject()

                lowered = name.lower()
                if (
                    lowered.endswith("/vbaproject.bin")
                    or lowered == "vbaproject.bin"
                    or "/activex/" in f"/{lowered}"
                    or "/embeddings/" in f"/{lowered}"
                    or "/customui/" in f"/{lowered}"
                    or "/macrosheets/" in f"/{lowered}"
                    or lowered.endswith("/vbadata.xml")
                ):
                    reject()

            required = {"[Content_Types].xml", "_rels/.rels", main_part}
            if not required.issubset(names):
                reject()

            content_types_info = package.getinfo("[Content_Types].xml")
            relationships_info = package.getinfo("_rels/.rels")
            main_info = package.getinfo(main_part)
            if any(
                info.file_size > MAX_OFFICE_XML_BYTES
                for info in (content_types_info, relationships_info, main_info)
            ):
                reject()

            content_types_bytes = package.read(content_types_info)
            relationships_bytes = package.read(relationships_info)
            main_bytes = package.read(main_info)
            xml_payloads = (content_types_bytes, relationships_bytes, main_bytes)
            if any(
                b"\x00" in payload
                or b"<!DOCTYPE" in payload.upper()
                or b"<!ENTITY" in payload.upper()
                for payload in xml_payloads
            ):
                reject()

            content_types_root = ET.fromstring(content_types_bytes)
            relationships_root = ET.fromstring(relationships_bytes)
            main_root = ET.fromstring(main_bytes)

            if content_types_root.tag != expected_content_types_root:
                reject()
            if relationships_root.tag != expected_relationship_root or main_root.tag != expected_main_root:
                reject()

            for node in content_types_root.iter():
                content_type = str(node.attrib.get("ContentType", "")).lower()
                if "macroenabled" in content_type or "vbaproject" in content_type:
                    reject()

            declared_main_types = [
                node.attrib.get("ContentType")
                for node in content_types_root
                if node.tag.endswith("}Override")
                and node.attrib.get("PartName") == f"/{main_part}"
            ]
            if declared_main_types != [expected_content_type]:
                reject()

            office_relationships = [
                node for node in relationships_root
                if node.attrib.get("Type") == office_relationship_type
            ]
            if len(office_relationships) != 1:
                reject()
            relationship = office_relationships[0]
            if relationship.attrib.get("TargetMode", "Internal").lower() == "external":
                reject()
            raw_target = relationship.attrib.get("Target", "")
            if not raw_target or "\\" in raw_target or "?" in raw_target or "#" in raw_target:
                reject()
            normalized_target = posixpath.normpath(unquote(raw_target))
            if normalized_target != main_part or normalized_target.startswith("../"):
                reject()
    except HTTPException:
        raise
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        KeyError,
        OSError,
        RuntimeError,
        ValueError,
        EOFError,
        NotImplementedError,
        zlib.error,
        lzma.LZMAError,
        ET.ParseError,
    ) as exc:
        raise HTTPException(
            415,
            "ساختار بسته Office معتبر نیست یا شامل محتوای فعال/ماکرو است",
        ) from exc

def _detect_media_type(filename: str, supplied_type: str | None, data: bytes) -> str:
    extension = Path(filename).suffix.lower()
    expected = MIME_BY_EXTENSION.get(extension)
    if expected is None:
        raise HTTPException(415, "پسوند فایل مجاز نیست")
    media_type, signature = expected
    if not data.startswith(signature):
        raise HTTPException(415, "ساختار محتوای فایل با پسوند آن مطابقت ندارد")
    if supplied_type and supplied_type not in (media_type, "application/octet-stream"):
        raise HTTPException(415, "نوع محتوای اعلام‌شده با فایل مطابقت ندارد")
    if extension in {".docx", ".xlsx"}:
        _validate_office_package(data, extension=extension)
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

    def exists(self, object_key: str) -> bool:
        """Return whether an object exists, propagating storage I/O failures."""
        try:
            mode = self._path(object_key).stat().st_mode
        except FileNotFoundError:
            return False
        return stat.S_ISREG(mode)

    def ciphertext_sha256(self, object_key: str) -> str:
        """Hash the stored encrypted bytes without exposing their content."""
        path = self._path(object_key)
        try:
            encrypted = path.read_bytes()
        except FileNotFoundError as exc:
            raise HTTPException(404, "فایل سند در مخزن پیدا نشد") from exc
        return hashlib.sha256(encrypted).hexdigest()

    def write(
        self,
        *,
        object_key: str,
        company_id: str,
        contract_id: int,
        version_number: int,
        document_id: str,
        plaintext: bytes,
    ) -> str:
        """Encrypt and atomically create an object without overwriting an existing key.

        A hard-link promotion from a fully fsynced temporary file provides
        no-clobber semantics on the same filesystem. If the key already exists,
        FileExistsError is raised and the caller must verify/reuse that object.
        """
        target = self._path(object_key)
        folder = target.parent
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        if folder.is_symlink():
            raise HTTPException(500, "مسیر پوشه اسناد ناامن است")
        nonce = os.urandom(12)
        aad = self._associated_data(company_id, contract_id, version_number, document_id)
        encrypted = MAGIC + nonce + AESGCM(self._key).encrypt(nonce, plaintext, aad)
        ciphertext_digest = hashlib.sha256(encrypted).hexdigest()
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

            # os.replace() would overwrite a prior object after a retry race.
            # os.link() creates the destination atomically only when it is absent.
            os.link(temp_name, target)
            os.unlink(temp_name)
            temp_name = None
            if os.name != "nt":
                try:
                    directory_fd = os.open(folder, os.O_RDONLY)
                    try:
                        os.fsync(directory_fd)
                    finally:
                        os.close(directory_fd)
                except OSError:
                    # The object itself is fully fsynced; the durable intent lets
                    # the reconciler verify its presence after a restart.
                    pass
            return ciphertext_digest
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


def _current_contract_version(
    *, company_id: str, contract_id: int, actor: dict | None
) -> int:
    """Read the current version for fingerprinting; write path re-locks and revalidates."""
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        row = db.execute(
            "SELECT current_version FROM contracts WHERE id=? AND company_id=?",
            (contract_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
        return int(row["current_version"])


def _exact_duplicate_document_evidence(
    *,
    company_id: str,
    sha256: str,
    exclude_document_id: str,
    actor: dict | None,
    limit: int = 20,
) -> dict[str, Any]:
    """Return tenant-scoped exact-content matches without merging or hiding records.

    SHA-256 equality identifies byte-identical uploads only. It does not imply
    that two records have the same legal/business purpose, so callers receive
    evidence and must decide whether the new attachment is appropriate.
    """
    if not 1 <= int(limit) <= 100:
        raise ValueError("duplicate evidence limit must be between 1 and 100")
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        total_row = db.execute(
            """SELECT COUNT(*) AS total
               FROM contract_documents
               WHERE company_id=? AND sha256=? AND id<>?""",
            (company_id, sha256, exclude_document_id),
        ).fetchone()
        rows = db.execute(
            """SELECT id,contract_id,version_number,original_filename,created_at
               FROM contract_documents
               WHERE company_id=? AND sha256=? AND id<>?
               ORDER BY created_at DESC,id DESC
               LIMIT ?""",
            (company_id, sha256, exclude_document_id, int(limit)),
        ).fetchall()
    total = int(total_row["total"] if total_row else 0)
    matches = [
        {
            "document_id": row["id"],
            "contract_id": int(row["contract_id"]),
            "version_number": int(row["version_number"]),
            "original_filename": row["original_filename"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]
    return {
        "status": "exact_match_found" if total else "no_exact_match_found",
        "match_type": "sha256",
        "match_count": total,
        "matches": matches,
        "truncated": total > len(matches),
        "automatic_merge": False,
    }


def _document_metadata_for_intent(db, *, intent_id: str, company_id: str):
    row = db.execute(
        """SELECT id,company_id,contract_id,version_number,original_filename,
                  media_type,size_bytes,sha256,uploaded_by,created_at
           FROM contract_documents
           WHERE intent_id=? AND company_id=?""",
        (intent_id, company_id),
    ).fetchone()
    return dict(row) if row is not None else None


def _document_intent_contract(db, *, contract_id: int, company_id: str):
    statement = (
        "SELECT id,status,archive_status,current_version "
        "FROM contracts WHERE id=? AND company_id=?"
    )
    if is_postgres():
        statement += " FOR UPDATE"
    return db.execute(statement, (contract_id, company_id)).fetchone()


def _document_intent_retry_delay(attempt_count: int) -> int:
    """Bound transient storage retries with exponential backoff (5s to 5m)."""
    exponent = min(max(int(attempt_count) - 1, 0), 6)
    return min(300, 5 * (2 ** exponent))


def _release_document_intent_lease(
    *,
    intent_id: str,
    company_id: str,
    actor: dict | None,
    lease_owner: str,
    retry_delay_seconds: int | None = None,
    error_code: str | None = None,
) -> None:
    """Release only this request's lease; optionally defer a transient retry."""
    try:
        if retry_delay_seconds is not None and not 1 <= int(retry_delay_seconds) <= 3600:
            raise ValueError("retry_delay_seconds must be between 1 and 3600")
        if error_code is not None and not re.fullmatch(r"[a-z0-9_.-]{1,64}", error_code):
            raise ValueError("error_code must be a short non-sensitive machine code")
        with connect() as db:
            authorize_document_write_worker(db, actor, company_id)
            if retry_delay_seconds is None:
                db.execute(
                    """UPDATE document_write_intents
                       SET lease_owner=NULL,lease_expires_at=NULL,
                           updated_at=CURRENT_TIMESTAMP,
                           last_error_code=COALESCE(?,last_error_code)
                       WHERE id=? AND company_id=? AND lease_owner=?
                         AND state IN ('PREPARED','OBJECT_WRITTEN')""",
                    (error_code, intent_id, company_id, lease_owner),
                )
            elif is_postgres():
                db.execute(
                    """UPDATE document_write_intents
                       SET lease_owner=NULL,lease_expires_at=NULL,
                           next_attempt_at=CURRENT_TIMESTAMP + (? * INTERVAL '1 second'),
                           last_error_code=COALESCE(?,last_error_code),
                           updated_at=CURRENT_TIMESTAMP
                       WHERE id=? AND company_id=? AND lease_owner=?
                         AND state IN ('PREPARED','OBJECT_WRITTEN')""",
                    (int(retry_delay_seconds), error_code, intent_id, company_id, lease_owner),
                )
            else:
                db.execute(
                    """UPDATE document_write_intents
                       SET lease_owner=NULL,lease_expires_at=NULL,
                           next_attempt_at=datetime('now', '+' || ? || ' seconds'),
                           last_error_code=COALESCE(?,last_error_code),
                           updated_at=CURRENT_TIMESTAMP
                       WHERE id=? AND company_id=? AND lease_owner=?
                         AND state IN ('PREPARED','OBJECT_WRITTEN')""",
                    (int(retry_delay_seconds), error_code, intent_id, company_id, lease_owner),
                )
            db.commit()
    except Exception:
        # Lease expiry remains the safe fallback if immediate release is unavailable.
        pass


def _read_committed_document_after_reconnect(
    *,
    intent_id: str,
    company_id: str,
    actor: dict | None,
    release_lease_owner: str | None = None,
):
    """Read an uncertain final COMMIT using a fresh connection; never delete here."""
    try:
        with connect() as db:
            authorize_document_write_worker(db, actor, company_id)
            intent = get_document_write_intent(
                db, intent_id=intent_id, company_id=company_id
            )
            if intent is None or intent["state"] != "COMMITTED":
                if (
                    intent is not None
                    and release_lease_owner is not None
                    and intent["lease_owner"] == release_lease_owner
                    and intent["state"] in {"PREPARED", "OBJECT_WRITTEN"}
                ):
                    retry_delay = _document_intent_retry_delay(
                        int(intent.get("attempt_count") or 1)
                    )
                    if is_postgres():
                        db.execute(
                            """UPDATE document_write_intents
                               SET lease_owner=NULL,lease_expires_at=NULL,
                                   next_attempt_at=CURRENT_TIMESTAMP + (? * INTERVAL '1 second'),
                                   updated_at=CURRENT_TIMESTAMP
                               WHERE id=? AND company_id=? AND lease_owner=?
                                 AND state IN ('PREPARED','OBJECT_WRITTEN')""",
                            (retry_delay, intent_id, company_id, release_lease_owner),
                        )
                    else:
                        db.execute(
                            """UPDATE document_write_intents
                               SET lease_owner=NULL,lease_expires_at=NULL,
                                   next_attempt_at=datetime('now', '+' || ? || ' seconds'),
                                   updated_at=CURRENT_TIMESTAMP
                               WHERE id=? AND company_id=? AND lease_owner=?
                                 AND state IN ('PREPARED','OBJECT_WRITTEN')""",
                            (retry_delay, intent_id, company_id, release_lease_owner),
                        )
                    db.commit()
                return None
            return _document_metadata_for_intent(
                db, intent_id=intent_id, company_id=company_id
            )
    except Exception:
        return None


def _quarantine_document_intent(
    *,
    intent_id: str,
    company_id: str,
    actor: dict | None,
    error_code: str,
    expected_lease_owner: str | None = None,
) -> None:
    try:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            authorize_document_write_worker(db, actor, company_id)
            current = get_document_write_intent(
                db, intent_id=intent_id, company_id=company_id
            )
            if current and current["state"] in {"PREPARED", "OBJECT_WRITTEN"}:
                previous_state = current["state"]
                updated = transition_document_write_intent(
                    db,
                    intent_id=intent_id,
                    company_id=company_id,
                    expected_state=previous_state,
                    new_state="QUARANTINED",
                    error_code=error_code,
                    expected_lease_owner=expected_lease_owner,
                )
                if updated["state"] == "QUARANTINED":
                    write_audit_fail_closed(
                        db,
                        company_id=company_id,
                        actor=actor,
                        entity_type="document_write_intent",
                        entity_id=intent_id,
                        action="contract.document_write_quarantined",
                        version_number=int(current["version_number"]),
                        details={
                            "error_code": error_code,
                            "previous_state": previous_state,
                        },
                    )
            db.commit()
    except HTTPException as exc:
        if exc.status_code == 503 and expected_lease_owner is not None:
            _read_committed_document_after_reconnect(
                intent_id=intent_id,
                company_id=company_id,
                actor=actor,
                release_lease_owner=expected_lease_owner,
            )
        raise


def _reconcile_one_document_write_intent(
    *,
    intent_id: str,
    company_id: str,
    actor: dict | None,
) -> dict:
    """Safely resume a previously authorized write without deleting any object.

    This operation is intentionally supervisor-triggered and tenant-scoped.
    PREPARED without an object is left available for a client retry. Invalid or
    missing OBJECT_WRITTEN objects are quarantined. Stale contract versions
    move to CLEANUP_PENDING, but the object is retained for a separate reviewed
    retention/cleanup process.
    """
    lease_owner = uuid.uuid4().hex
    try:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            authorize_document_reconciliation(db, actor, company_id)
            current = get_document_write_intent(
                db, intent_id=intent_id, company_id=company_id
            )
            if current is None:
                db.commit()
                return {"intent_id": intent_id, "status": "not_found"}
            if current["state"] == "COMMITTED":
                metadata = _document_metadata_for_intent(
                    db, intent_id=intent_id, company_id=company_id
                )
                db.commit()
                return {
                    "intent_id": intent_id,
                    "document_id": metadata["id"] if metadata else None,
                    "status": "already_committed" if metadata else "quarantined",
                }
            if current["state"] not in {"PREPARED", "OBJECT_WRITTEN"}:
                db.commit()
                return {"intent_id": intent_id, "status": current["state"].lower()}
            claimed = claim_document_write_intent(
                db,
                intent_id=intent_id,
                company_id=company_id,
                lease_owner=lease_owner,
                lease_seconds=180,
            )
            db.commit()
    except DocumentWriteIntentError:
        # Another live worker may own the lease, or the state may have changed.
        try:
            with connect() as db:
                authorize_document_reconciliation(db, actor, company_id)
                current = get_document_write_intent(
                    db, intent_id=intent_id, company_id=company_id
                )
            if current is None:
                return {"intent_id": intent_id, "status": "not_found"}
            if current["state"] == "COMMITTED":
                metadata = _read_committed_document_after_reconnect(
                    intent_id=intent_id, company_id=company_id, actor=actor
                )
                return {
                    "intent_id": intent_id,
                    "document_id": metadata["id"] if metadata else None,
                    "status": "already_committed" if metadata else "quarantined",
                }
            return {"intent_id": intent_id, "status": "busy_or_changed"}
        except Exception:
            return {"intent_id": intent_id, "status": "retryable_error"}

    try:
        store = EncryptedDocumentStore()
        object_exists = store.exists(claimed["object_key"])
    except OSError:
        _release_document_intent_lease(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            lease_owner=lease_owner,
            retry_delay_seconds=_document_intent_retry_delay(claimed["attempt_count"]),
            error_code="reconcile_storage_io_retry",
        )
        return {"intent_id": intent_id, "status": "retryable_error"}
    except HTTPException as exc:
        if exc.status_code == 503:
            _release_document_intent_lease(
                intent_id=intent_id,
                company_id=company_id,
                actor=actor,
                lease_owner=lease_owner,
                retry_delay_seconds=_document_intent_retry_delay(claimed["attempt_count"]),
                error_code="reconcile_document_store_unavailable",
            )
            return {"intent_id": intent_id, "status": "retryable_error"}
        _quarantine_document_intent(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            error_code="reconcile_object_path_invalid",
            expected_lease_owner=lease_owner,
        )
        return {"intent_id": intent_id, "status": "quarantined"}

    if not object_exists:
        if claimed["state"] == "PREPARED":
            _release_document_intent_lease(
                intent_id=intent_id,
                company_id=company_id,
                actor=actor,
                lease_owner=lease_owner,
                retry_delay_seconds=_document_intent_retry_delay(claimed["attempt_count"]),
            )
            return {"intent_id": intent_id, "status": "awaiting_object"}
        _quarantine_document_intent(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            error_code="reconcile_written_object_missing",
            expected_lease_owner=lease_owner,
        )
        return {"intent_id": intent_id, "status": "quarantined"}

    try:
        plaintext = store.read(
            object_key=claimed["object_key"],
            company_id=company_id,
            contract_id=int(claimed["contract_id"]),
            version_number=int(claimed["version_number"]),
            document_id=claimed["document_id"],
        )
        ciphertext_digest = store.ciphertext_sha256(claimed["object_key"])
    except OSError:
        _release_document_intent_lease(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            lease_owner=lease_owner,
            retry_delay_seconds=_document_intent_retry_delay(claimed["attempt_count"]),
            error_code="reconcile_storage_io_retry",
        )
        return {"intent_id": intent_id, "status": "retryable_error"}
    except HTTPException:
        _quarantine_document_intent(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            error_code="reconcile_encrypted_object_invalid",
            expected_lease_owner=lease_owner,
        )
        return {"intent_id": intent_id, "status": "quarantined"}

    if hashlib.sha256(plaintext).hexdigest() != claimed["plaintext_sha256"]:
        _quarantine_document_intent(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            error_code="reconcile_plaintext_hash_mismatch",
            expected_lease_owner=lease_owner,
        )
        return {"intent_id": intent_id, "status": "quarantined"}
    if (
        claimed["state"] == "OBJECT_WRITTEN"
        and claimed["ciphertext_sha256"] != ciphertext_digest
    ):
        _quarantine_document_intent(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            error_code="reconcile_ciphertext_hash_mismatch",
            expected_lease_owner=lease_owner,
        )
        return {"intent_id": intent_id, "status": "quarantined"}

    try:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            authorize_document_reconciliation(db, actor, company_id)
            current = get_document_write_intent(
                db, intent_id=intent_id, company_id=company_id, for_update=True
            )
            if current is None:
                raise DocumentWriteIntentNotFound("Document write intent was not found")
            if current["state"] == "COMMITTED":
                metadata = _document_metadata_for_intent(
                    db, intent_id=intent_id, company_id=company_id
                )
                db.commit()
                return {
                    "intent_id": intent_id,
                    "document_id": metadata["id"] if metadata else None,
                    "status": "already_committed" if metadata else "quarantined",
                }
            if (
                current["lease_owner"] != lease_owner
                or current["state"] not in {"PREPARED", "OBJECT_WRITTEN"}
            ):
                raise InvalidDocumentWriteIntentTransition(
                    "The document reconciliation lease was transferred"
                )

            contract = _document_intent_contract(
                db,
                contract_id=int(current["contract_id"]),
                company_id=company_id,
            )
            if (
                contract is None
                or contract["archive_status"] == "archived"
                or contract["status"] == "archived"
                or int(contract["current_version"]) != int(current["version_number"])
            ):
                previous_state = current["state"]
                transition_document_write_intent(
                    db,
                    intent_id=intent_id,
                    company_id=company_id,
                    expected_state=previous_state,
                    new_state="CLEANUP_PENDING",
                    error_code="reconcile_contract_version_not_current",
                    expected_lease_owner=lease_owner,
                )
                write_audit_fail_closed(
                    db,
                    company_id=company_id,
                    actor=actor,
                    entity_type="document_write_intent",
                    entity_id=intent_id,
                    action="contract.document_write_cleanup_pending",
                    version_number=int(current["version_number"]),
                    details={
                        "error_code": "reconcile_contract_version_not_current",
                        "previous_state": previous_state,
                    },
                )
                db.commit()
                return {"intent_id": intent_id, "status": "cleanup_pending"}

            existing = db.execute(
                """SELECT id,company_id,contract_id,version_number,intent_id,
                          object_key,original_filename,media_type,size_bytes,sha256,
                          uploaded_by
                   FROM contract_documents
                   WHERE intent_id=? AND company_id=?""",
                (intent_id, company_id),
            ).fetchone()
            expected_metadata = {
                "id": current["document_id"],
                "company_id": company_id,
                "contract_id": int(current["contract_id"]),
                "version_number": int(current["version_number"]),
                "intent_id": intent_id,
                "object_key": current["object_key"],
                "original_filename": current["original_filename"],
                "media_type": current["media_type"],
                "size_bytes": int(current["size_bytes"]),
                "sha256": current["plaintext_sha256"],
                "uploaded_by": current["created_by"],
            }
            if existing is not None and any(
                existing[key] != value for key, value in expected_metadata.items()
            ):
                previous_state = current["state"]
                transition_document_write_intent(
                    db,
                    intent_id=intent_id,
                    company_id=company_id,
                    expected_state=previous_state,
                    new_state="QUARANTINED",
                    error_code="reconcile_metadata_mismatch",
                    expected_lease_owner=lease_owner,
                )
                write_audit_fail_closed(
                    db,
                    company_id=company_id,
                    actor=actor,
                    entity_type="document_write_intent",
                    entity_id=intent_id,
                    action="contract.document_write_quarantined",
                    version_number=int(current["version_number"]),
                    details={
                        "error_code": "reconcile_metadata_mismatch",
                        "previous_state": previous_state,
                    },
                )
                db.commit()
                return {"intent_id": intent_id, "status": "quarantined"}

            if current["state"] == "PREPARED":
                transition_document_write_intent(
                    db,
                    intent_id=intent_id,
                    company_id=company_id,
                    expected_state="PREPARED",
                    new_state="OBJECT_WRITTEN",
                    ciphertext_sha256=ciphertext_digest,
                    lease_owner=lease_owner,
                    lease_expires_at=current["lease_expires_at"],
                    expected_lease_owner=lease_owner,
                )

            if existing is None:
                db.execute(
                    """INSERT INTO contract_documents(
                           id,company_id,contract_id,version_number,intent_id,object_key,
                           original_filename,media_type,size_bytes,sha256,uploaded_by
                       ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        current["document_id"], company_id, current["contract_id"],
                        current["version_number"], intent_id, current["object_key"],
                        current["original_filename"], current["media_type"],
                        current["size_bytes"], current["plaintext_sha256"],
                        current["created_by"],
                    ),
                )
                write_audit_fail_closed(
                    db,
                    company_id=company_id,
                    actor=actor,
                    entity_type="contract_document",
                    entity_id=current["document_id"],
                    action="contract.document_reconciled",
                    version_number=int(current["version_number"]),
                    details={
                        "intent_id": intent_id,
                        "operation_kind": current["operation_kind"],
                        "original_uploaded_by": current["created_by"],
                        "filename": current["original_filename"],
                        "sha256": current["plaintext_sha256"],
                        "ciphertext_sha256": ciphertext_digest,
                    },
                )

            transition_document_write_intent(
                db,
                intent_id=intent_id,
                company_id=company_id,
                expected_state="OBJECT_WRITTEN",
                new_state="COMMITTED",
                expected_lease_owner=lease_owner,
            )
            metadata = _document_metadata_for_intent(
                db, intent_id=intent_id, company_id=company_id
            )
            if metadata is None:
                raise RuntimeError("Reconciled document metadata could not be read")
            db.commit()
            return {
                "intent_id": intent_id,
                "document_id": metadata["id"],
                "status": "committed",
            }
    except HTTPException as exc:
        committed = _read_committed_document_after_reconnect(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            release_lease_owner=lease_owner,
        )
        if committed is not None:
            return {
                "intent_id": intent_id,
                "document_id": committed["id"],
                "status": "committed_after_reconnect",
            }
        _release_document_intent_lease(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            lease_owner=lease_owner,
        )
        if exc.status_code == 503:
            raise
        return {"intent_id": intent_id, "status": "retryable_error"}
    except Exception:
        committed = _read_committed_document_after_reconnect(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            release_lease_owner=lease_owner,
        )
        if committed is not None:
            return {
                "intent_id": intent_id,
                "document_id": committed["id"],
                "status": "committed_after_reconnect",
            }
        _release_document_intent_lease(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
            lease_owner=lease_owner,
        )
        return {"intent_id": intent_id, "status": "retryable_error"}


def _persist_contract_document(
    *,
    store: EncryptedDocumentStore,
    company_id: str,
    contract_id: int,
    version_number: int,
    plaintext: bytes,
    filename: str,
    media_type: str,
    operation_kind: str,
    idempotency_key: str | None,
    actor: dict | None,
    audit_action: str,
    audit_details: dict,
) -> tuple[dict, str, bool]:
    """Durably persist an encrypted document through the intent ledger.

    A visible or ambiguous final COMMIT never causes the object to be deleted.
    The same Idempotency-Key can resume PREPARED/OBJECT_WRITTEN work or replay
    a COMMITTED result after a lost HTTP response.
    """
    digest = hashlib.sha256(plaintext).hexdigest()
    created_by = actor["email"] if actor else "development"
    fingerprint = document_request_fingerprint(
        company_id=company_id,
        contract_id=contract_id,
        version_number=version_number,
        operation_kind=operation_kind,
        plaintext_sha256=digest,
        size_bytes=len(plaintext),
        media_type=media_type,
        original_filename=filename,
        created_by=created_by,
    )

    # Phase 1: reserve durable intent before any final object is created.
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        contract = _document_intent_contract(
            db, contract_id=contract_id, company_id=company_id
        )
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")

        if idempotency_key is not None:
            existing = db.execute(
                """SELECT id,request_fingerprint FROM document_write_intents
                   WHERE company_id=? AND created_by=? AND operation_kind=?
                     AND idempotency_key=?""",
                (company_id, created_by, operation_kind, idempotency_key),
            ).fetchone()
            if existing is not None and existing["request_fingerprint"] != fingerprint:
                raise HTTPException(409, "کلید Idempotency قبلاً برای محتوای متفاوتی استفاده شده است")
            if existing is not None:
                intent = get_document_write_intent(
                    db, intent_id=existing["id"], company_id=company_id
                )
            else:
                intent = None
        else:
            intent = None

        replayed = intent is not None
        if intent is not None and intent["state"] == "COMMITTED":
            metadata = _document_metadata_for_intent(
                db, intent_id=intent["id"], company_id=company_id
            )
            if metadata is None:
                raise HTTPException(500, "وضعیت سند ثبت‌شده با فراداده آن سازگار نیست")
            db.commit()
            return metadata, intent["id"], True

        if (
            contract["archive_status"] == "archived"
            or contract["status"] == "archived"
            or int(contract["current_version"]) != int(version_number)
        ):
            # Do not change a pending intent here: another worker may still own
            # its lease while writing the encrypted object. The supervisor
            # reconciler will acquire the lease and mark CLEANUP_PENDING safely.
            raise HTTPException(
                409,
                "افزودن سند فقط برای نسخه جاری و بایگانی‌نشده قرارداد مجاز است؛ "
                "عملیات قبلی در صورت وجود از مسیر بازیابی مدیر شرکت تعیین‌تکلیف می‌شود",
            )

        document_id = intent["document_id"] if intent is not None else uuid.uuid4().hex
        object_key = (
            intent["object_key"]
            if intent is not None
            else f"{document_id[:2]}/{document_id}.enc"
        )
        try:
            intent = create_or_get_document_write_intent(
                db,
                company_id=company_id,
                contract_id=contract_id,
                version_number=version_number,
                document_id=document_id,
                object_key=object_key,
                operation_kind=operation_kind,
                idempotency_key=idempotency_key,
                request_fingerprint=fingerprint,
                plaintext_sha256=digest,
                size_bytes=len(plaintext),
                media_type=media_type,
                original_filename=filename,
                created_by=created_by,
            )
        except IdempotencyFingerprintMismatch as exc:
            raise HTTPException(
                409, "کلید Idempotency هم‌زمان برای محتوای متفاوتی ثبت شده است"
            ) from exc
        db.commit()

    # Phase 2: one worker owns the intent while it verifies/writes the object.
    lease_owner = uuid.uuid4().hex
    try:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            authorize_company(db, actor, company_id, "specialist")
            claimed = claim_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id=company_id,
                lease_owner=lease_owner,
                lease_seconds=180,
            )
            db.commit()
    except DocumentWriteIntentError as exc:
        committed = _read_committed_document_after_reconnect(
            intent_id=intent["id"], company_id=company_id, actor=actor,
            release_lease_owner=lease_owner,
        )
        if committed is not None:
            return committed, intent["id"], True
        raise HTTPException(
            409,
            "عملیات ذخیره سند توسط پردازش دیگری در حال انجام است؛ با همان کلید Idempotency تلاش کنید",
            headers={"Retry-After": "2"},
        ) from exc

    if claimed["state"] not in {"PREPARED", "OBJECT_WRITTEN"}:
        raise HTTPException(409, "وضعیت عملیات ذخیره سند اجازه ادامه نمی‌دهد")

    # Phase 3: verify a previously promoted object or atomically create it
    # without overwriting a file left by a concurrent retry or a prior crash.
    object_exists = store.exists(intent["object_key"])
    if object_exists:
        try:
            stored_plaintext = store.read(
                object_key=intent["object_key"],
                company_id=company_id,
                contract_id=contract_id,
                version_number=version_number,
                document_id=intent["document_id"],
            )
            ciphertext_digest = store.ciphertext_sha256(intent["object_key"])
        except HTTPException as exc:
            _quarantine_document_intent(
                intent_id=intent["id"], company_id=company_id, actor=actor,
                error_code="encrypted_object_invalid",
                expected_lease_owner=lease_owner,
            )
            raise HTTPException(409, "فایل رمزگذاری‌شده ناسازگار است و به قرنطینه منتقل شد") from exc
        if hashlib.sha256(stored_plaintext).hexdigest() != digest:
            _quarantine_document_intent(
                intent_id=intent["id"], company_id=company_id, actor=actor,
                error_code="plaintext_hash_mismatch",
                expected_lease_owner=lease_owner,
            )
            raise HTTPException(409, "محتوای فایل با اثرانگشت عملیات مطابقت ندارد؛ فایل قرنطینه شد")
        if (
            claimed["state"] == "OBJECT_WRITTEN"
            and claimed["ciphertext_sha256"] != ciphertext_digest
        ):
            _quarantine_document_intent(
                intent_id=intent["id"], company_id=company_id, actor=actor,
                error_code="ciphertext_hash_mismatch",
                expected_lease_owner=lease_owner,
            )
            raise HTTPException(409, "تمامیت فایل رمزگذاری‌شده تأیید نشد؛ فایل قرنطینه شد")
    else:
        if claimed["state"] == "OBJECT_WRITTEN":
            _quarantine_document_intent(
                intent_id=intent["id"], company_id=company_id, actor=actor,
                error_code="written_object_missing",
                expected_lease_owner=lease_owner,
            )
            raise HTTPException(409, "فایلی که قبلاً ثبت شده بود در مخزن پیدا نشد؛ عملیات قرنطینه شد")
        try:
            ciphertext_digest = store.write(
                object_key=intent["object_key"],
                company_id=company_id,
                contract_id=contract_id,
                version_number=version_number,
                document_id=intent["document_id"],
                plaintext=plaintext,
            )
        except FileExistsError:
            # Another process may have promoted the same server-generated key.
            try:
                stored_plaintext = store.read(
                    object_key=intent["object_key"],
                    company_id=company_id,
                    contract_id=contract_id,
                    version_number=version_number,
                    document_id=intent["document_id"],
                )
                ciphertext_digest = store.ciphertext_sha256(intent["object_key"])
            except HTTPException as exc:
                _quarantine_document_intent(
                    intent_id=intent["id"], company_id=company_id, actor=actor,
                    error_code="encrypted_object_race_invalid",
                    expected_lease_owner=lease_owner,
                )
                raise HTTPException(409, "فایل ایجادشده توسط درخواست هم‌زمان معتبر نیست") from exc
            if hashlib.sha256(stored_plaintext).hexdigest() != digest:
                _quarantine_document_intent(
                    intent_id=intent["id"], company_id=company_id, actor=actor,
                    error_code="concurrent_plaintext_mismatch",
                    expected_lease_owner=lease_owner,
                )
                raise HTTPException(409, "محتوای فایل هم‌زمان با درخواست جاری متفاوت است")
        except Exception as exc:
            # PREPARED remains durable; a later retry can inspect the key and
            # resume. Do not remove a possibly promoted object on uncertainty.
            _release_document_intent_lease(
                intent_id=intent["id"], company_id=company_id,
                actor=actor, lease_owner=lease_owner,
            )
            raise HTTPException(
                503,
                "ثبت پایدار سند آغاز شده اما نوشتن فایل کامل تأیید نشد؛ با همان کلید Idempotency تلاش کنید",
            ) from exc

    if claimed["state"] == "PREPARED":
        try:
            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                authorize_company(db, actor, company_id, "specialist")
                current = get_document_write_intent(
                    db, intent_id=intent["id"], company_id=company_id
                )
                if current is None:
                    raise HTTPException(404, "عملیات ذخیره سند پیدا نشد")
                if current["state"] == "PREPARED":
                    transition_document_write_intent(
                        db,
                        intent_id=intent["id"],
                        company_id=company_id,
                        expected_state="PREPARED",
                        new_state="OBJECT_WRITTEN",
                        ciphertext_sha256=ciphertext_digest,
                        lease_owner=lease_owner,
                        lease_expires_at=claimed["lease_expires_at"],
                        expected_lease_owner=lease_owner,
                    )
                elif (
                    current["state"] != "OBJECT_WRITTEN"
                    or current["ciphertext_sha256"] != ciphertext_digest
                ):
                    raise InvalidDocumentWriteIntentTransition(
                        "The encrypted object state changed while it was being verified"
                    )
                db.commit()
        except Exception as exc:
            # The object is kept. Release only this worker's lease after verifying
            # the database state; a future retry can inspect the same object key.
            _read_committed_document_after_reconnect(
                intent_id=intent["id"], company_id=company_id, actor=actor,
                release_lease_owner=lease_owner,
            )
            raise HTTPException(
                503,
                "فایل رمزگذاری‌شده نوشته شد اما ثبت وضعیت آن در پایگاه داده تأیید نشد؛ با همان کلید Idempotency تلاش کنید",
            ) from exc

    # Phase 4: attach metadata, append audit, and mark COMMITTED atomically.
    try:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            authorize_company(db, actor, company_id, "specialist")
            contract = _document_intent_contract(
                db, contract_id=contract_id, company_id=company_id
            )
            current = get_document_write_intent(
                db, intent_id=intent["id"], company_id=company_id
            )
            if current is None:
                raise HTTPException(404, "عملیات ذخیره سند پیدا نشد")
            if current["state"] == "COMMITTED":
                metadata = _document_metadata_for_intent(
                    db, intent_id=intent["id"], company_id=company_id
                )
                if metadata is None:
                    raise HTTPException(500, "سند متعهدشده فاقد فراداده است")
                db.commit()
                return metadata, intent["id"], True
            if current["state"] != "OBJECT_WRITTEN":
                raise InvalidDocumentWriteIntentTransition(
                    "Only an OBJECT_WRITTEN intent can be finalized"
                )
            if (
                contract is None
                or contract["archive_status"] == "archived"
                or contract["status"] == "archived"
                or int(contract["current_version"]) != int(version_number)
            ):
                transition_document_write_intent(
                    db,
                    intent_id=intent["id"],
                    company_id=company_id,
                    expected_state="OBJECT_WRITTEN",
                    new_state="CLEANUP_PENDING",
                    error_code="contract_version_changed_before_finalize",
                    expected_lease_owner=lease_owner,
                )
                write_audit_fail_closed(
                    db,
                    company_id=company_id,
                    actor=actor,
                    entity_type="document_write_intent",
                    entity_id=intent["id"],
                    action="contract.document_write_cleanup_pending",
                    version_number=int(current["version_number"]),
                    details={
                        "error_code": "contract_version_changed_before_finalize",
                        "previous_state": "OBJECT_WRITTEN",
                    },
                )
                db.commit()
                raise HTTPException(409, "نسخه قرارداد هنگام ذخیره سند تغییر کرده است؛ عملیات برای پاک‌سازی کنترل‌شده علامت‌گذاری شد")

            existing_metadata = _document_metadata_for_intent(
                db, intent_id=intent["id"], company_id=company_id
            )
            if existing_metadata is None:
                db.execute(
                    """INSERT INTO contract_documents(
                           id,company_id,contract_id,version_number,intent_id,object_key,
                           original_filename,media_type,size_bytes,sha256,uploaded_by
                       ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        intent["document_id"], company_id, contract_id, version_number,
                        intent["id"], intent["object_key"], filename, media_type,
                        len(plaintext), digest, created_by,
                    ),
                )
                write_audit_fail_closed(
                    db,
                    company_id=company_id,
                    actor=actor,
                    entity_type="contract_document",
                    entity_id=intent["document_id"],
                    action=audit_action,
                    version_number=version_number,
                    details={
                        **audit_details,
                        "contract_id": contract_id,
                        "filename": filename,
                        "size_bytes": len(plaintext),
                        "sha256": digest,
                        "intent_id": intent["id"],
                    },
                )
            transition_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id=company_id,
                expected_state="OBJECT_WRITTEN",
                new_state="COMMITTED",
                expected_lease_owner=lease_owner,
            )
            metadata = db.execute(
                """SELECT id,company_id,contract_id,version_number,original_filename,
                          media_type,size_bytes,sha256,uploaded_by,created_at
                   FROM contract_documents WHERE intent_id=? AND company_id=?""",
                (intent["id"], company_id),
            ).fetchone()
            if metadata is None:
                raise HTTPException(500, "ثبت نهایی سند کامل نشد")
            db.commit()
            return dict(metadata), intent["id"], replayed
    except HTTPException as exc:
        if exc.status_code == 503:
            # A required audit append failed before the atomic metadata/COMMITTED
            # transaction could commit. Read after reconnect and release only
            # this worker's lease; retain the encrypted object for same-key retry.
            committed = _read_committed_document_after_reconnect(
                intent_id=intent["id"], company_id=company_id, actor=actor,
                release_lease_owner=lease_owner,
            )
            if committed is not None:
                return committed, intent["id"], True
            retry_headers = dict(exc.headers or {})
            retry_headers.setdefault("Retry-After", "2")
            exc.headers = retry_headers
        raise
    except Exception as exc:
        # COMMIT may have succeeded even if its acknowledgement was lost.
        # Read-after-reconnect decides; the encrypted object is never deleted.
        committed = _read_committed_document_after_reconnect(
            intent_id=intent["id"], company_id=company_id, actor=actor,
            release_lease_owner=lease_owner,
        )
        if committed is not None:
            return committed, intent["id"], True
        raise HTTPException(
            503,
            "نتیجه نهایی ذخیره سند هنوز قطعی نیست؛ فایل نگهداری شده است. با همان کلید Idempotency دوباره تلاش کنید",
            headers={"Retry-After": "2"},
        ) from exc


@router.post("/companies/{company_id}/document-write-intents/reconcile")
def reconcile_company_document_write_intents(
    company_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    actor: dict | None = Depends(current_actor_optional),
):
    """Manually reconcile pending document writes for a company supervisor.

    The operation never deletes encrypted objects. CLEANUP_PENDING and
    QUARANTINED outcomes require a separate reviewed retention process.
    """
    with connect() as db:
        authorize_document_reconciliation(db, actor, company_id)
        if is_postgres():
            due_filter = "next_attempt_at <= CURRENT_TIMESTAMP"
            lease_priority = (
                "CASE WHEN lease_owner IS NULL OR lease_expires_at IS NULL "
                "OR lease_expires_at <= CURRENT_TIMESTAMP THEN 0 ELSE 1 END"
            )
        else:
            due_filter = "julianday(next_attempt_at) <= julianday('now')"
            lease_priority = (
                "CASE WHEN lease_owner IS NULL OR lease_expires_at IS NULL "
                "OR julianday(lease_expires_at) <= julianday('now') THEN 0 ELSE 1 END"
            )
        rows = db.execute(
            f"""SELECT id FROM document_write_intents
               WHERE company_id=? AND state IN ('PREPARED','OBJECT_WRITTEN')
                 AND {due_filter}
               ORDER BY {lease_priority},created_at ASC,id ASC
               LIMIT ?""",
            (company_id, limit),
        ).fetchall()
        intent_ids = [row["id"] for row in rows]

    results = [
        _reconcile_one_document_write_intent(
            intent_id=intent_id,
            company_id=company_id,
            actor=actor,
        )
        for intent_id in intent_ids
    ]
    counts: dict[str, int] = {}
    for result in results:
        status = result["status"]
        counts[status] = counts.get(status, 0) + 1
    return {
        "company_id": company_id,
        "checked": len(results),
        "counts": counts,
        "results": results,
        "automatic_deletion": False,
    }


@router.post("/companies/{company_id}/documents/exact-duplicate-check")
async def exact_duplicate_document_check(
    company_id: str,
    file: UploadFile = File(...),
    actor: dict | None = Depends(current_actor_optional),
):
    """Check for byte-identical same-company documents without storing the upload.

    This is a read-only preflight. It never merges, replaces, deletes, or mutates
    existing document metadata and it does not change upload idempotency results.
    """
    _safe_original_name(file.filename)
    data = await file.read(MAX_DOCUMENT_BYTES + 1)
    if not data:
        raise HTTPException(422, "فایل خالی قابل بررسی نیست")
    if len(data) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, "حداکثر حجم مجاز هر سند ۱۰ مگابایت است")
    malware_scan = await run_in_threadpool(
        _scan_document_upload,
        company_id=company_id,
        actor=actor,
        filename=file.filename or "document",
        data=data,
    )
    media_type = _detect_media_type(file.filename, file.content_type, data)
    evidence = _exact_duplicate_document_evidence(
        company_id=company_id,
        sha256=hashlib.sha256(data).hexdigest(),
        exclude_document_id="",
        actor=actor,
    )
    return {
        "company_id": company_id,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size_bytes": len(data),
        "media_type": media_type,
        "malware_scan": malware_scan,
        "duplicate_check": evidence,
    }


def _inspect_contract_document_archive(
    *,
    archive_bytes: bytes,
    company_id: str,
    actor: dict | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Safely inspect a ZIP of contract attachments without writing any content.

    Rejects path traversal, absolute/drive paths, symlinks, encrypted ZIP entries,
    special files, duplicate archive paths, oversized entries, excessive expansion,
    and archives with too many central-directory entries. Each regular file is then
    checked with the same extension/signature validation as ordinary uploads.
    """
    if not archive_bytes or len(archive_bytes) > MAX_DOCUMENT_ARCHIVE_BYTES:
        raise HTTPException(413, "حجم بسته ZIP باید کمتر از ۵۰ مگابایت باشد")

    try:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes), mode="r")
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise HTTPException(422, "ساختار فایل ZIP معتبر نیست") from exc

    prepared: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    seen_hashes: dict[str, int] = {}
    aggregate_bytes = 0
    file_index = 0

    with archive:
        infos = archive.infolist()
        if not infos:
            raise HTTPException(422, "بسته ZIP خالی است")
        if len(infos) > MAX_DOCUMENT_ARCHIVE_ENTRIES:
            raise HTTPException(
                413,
                f"تعداد ورودی‌های ZIP از سقف {MAX_DOCUMENT_ARCHIVE_ENTRIES} بیشتر است",
            )

        for info in infos:
            raw_name = info.filename or ""
            if (
                not raw_name
                or "\x00" in raw_name
                or "\\" in raw_name
                or ":" in raw_name
                or raw_name.startswith("/")
                or re.match(r"^[A-Za-z]:", raw_name)
            ):
                raise HTTPException(422, "مسیر یکی از ورودی‌های ZIP ناامن است")

            normalized_path = unicodedata.normalize("NFC", raw_name)
            parts = normalized_path.split("/")
            if any(part in ("", ".", "..") for part in parts[:-1]) or (
                not info.is_dir() and parts[-1] in ("", ".", "..")
            ):
                raise HTTPException(422, "مسیر یکی از ورودی‌های ZIP ناامن است")
            # Keep the archive path for preview only, and strip control/format
            # characters before it reaches logs, reports or the browser UI.
            display_path = "/".join(_safe_original_name(part) for part in parts)

            mode = (info.external_attr >> 16) & 0xFFFF
            file_type = stat.S_IFMT(mode)
            if stat.S_ISLNK(mode) or file_type not in (
                0,
                stat.S_IFREG,
                stat.S_IFDIR,
            ):
                raise HTTPException(422, "ZIP شامل پیوند نمادین یا فایل ویژه است")

            if info.is_dir():
                continue
            if file_index >= MAX_BATCH_DOCUMENTS:
                raise HTTPException(
                    413,
                    f"تعداد فایل‌های ZIP از سقف {MAX_BATCH_DOCUMENTS} بیشتر است",
                )

            path_key = normalized_path.casefold()
            if path_key in seen_paths:
                raise HTTPException(422, "مسیر تکراری در ZIP وجود دارد")
            seen_paths.add(path_key)

            if info.flag_bits & 0x1:
                raise HTTPException(422, "ZIP رمزگذاری‌شده پشتیبانی نمی‌شود")
            if info.compress_type not in (
                zipfile.ZIP_STORED,
                zipfile.ZIP_DEFLATED,
                zipfile.ZIP_BZIP2,
                zipfile.ZIP_LZMA,
            ):
                raise HTTPException(422, "روش فشرده‌سازی یکی از ورودی‌های ZIP پشتیبانی نمی‌شود")

            if info.file_size <= 0:
                results.append({
                    "index": file_index,
                    "archive_path": display_path,
                    "filename": _safe_original_name(parts[-1]),
                    "status": "rejected",
                    "error_code": "empty_file",
                    "detail": "فایل خالی است",
                })
                file_index += 1
                continue

            if info.file_size > MAX_DOCUMENT_BYTES:
                results.append({
                    "index": file_index,
                    "archive_path": display_path,
                    "filename": _safe_original_name(parts[-1]),
                    "status": "rejected",
                    "error_code": "file_too_large",
                    "detail": "حجم فایل از ۱۰ مگابایت بیشتر است",
                })
                file_index += 1
                continue

            aggregate_bytes += int(info.file_size)
            if aggregate_bytes > MAX_BATCH_DOCUMENT_BYTES:
                raise HTTPException(413, "حجم بازشدهٔ مجموع فایل‌های ZIP از ۵۰ مگابایت بیشتر است")

            if info.compress_size <= 0 or (
                info.file_size / max(info.compress_size, 1)
            ) > MAX_DOCUMENT_ARCHIVE_RATIO:
                raise HTTPException(413, "نسبت فشرده‌سازی ZIP بیش از حد مجاز است")

            try:
                with archive.open(info, mode="r") as member:
                    data = member.read(MAX_DOCUMENT_BYTES + 1)
            except (zipfile.BadZipFile, RuntimeError, EOFError, OSError, ValueError, zlib.error, lzma.LZMAError) as exc:
                raise HTTPException(422, "خواندن یکی از ورودی‌های ZIP ناموفق بود") from exc

            if len(data) != int(info.file_size) or len(data) > MAX_DOCUMENT_BYTES:
                raise HTTPException(422, "اندازهٔ واقعی یکی از ورودی‌های ZIP با فهرست آن سازگار نیست")

            filename = _safe_original_name(parts[-1])
            try:
                media_type = _detect_media_type(
                    filename, "application/octet-stream", data
                )
            except HTTPException as exc:
                results.append({
                    "index": file_index,
                    "archive_path": display_path,
                    "filename": filename,
                    "size_bytes": len(data),
                    "status": "rejected",
                    "error_code": "unsupported_or_invalid_file",
                    "detail": str(exc.detail),
                })
                file_index += 1
                continue

            digest = hashlib.sha256(data).hexdigest()
            try:
                duplicate_evidence = _exact_duplicate_document_evidence(
                    company_id=company_id,
                    sha256=digest,
                    exclude_document_id="",
                    actor=actor,
                )
            except HTTPException:
                raise
            first_batch_index = seen_hashes.get(digest)
            if first_batch_index is None:
                seen_hashes[digest] = file_index

            prepared.append({
                "index": file_index,
                "archive_path": display_path,
                "filename": filename,
                "plaintext": data,
                "media_type": media_type,
                "sha256": digest,
                "duplicate_check": duplicate_evidence,
                "batch_duplicate_of": first_batch_index,
            })
            results.append({
                "index": file_index,
                "archive_path": display_path,
                "filename": filename,
                "size_bytes": len(data),
                "sha256": digest,
                "media_type": media_type,
                "status": "ready",
                "duplicate_check": duplicate_evidence,
                "batch_duplicate_of": first_batch_index,
            })
            file_index += 1

    if file_index == 0:
        raise HTTPException(422, "بسته ZIP فاقد فایل سند قابل بررسی است")
    return prepared, results


@router.post("/contracts/{contract_id}/documents/archive-import")
async def import_contract_document_archive(
    contract_id: int,
    response: Response,
    company_id: str = Query(min_length=1, max_length=80),
    archive_file: UploadFile = File(..., alias="archive"),
    confirm: bool = Query(default=False),
    idempotency_key: str = Header(
        alias="Idempotency-Key", min_length=16, max_length=128
    ),
    archive_preview_token: str | None = Header(
        default=None, alias="X-Document-Archive-Preview"
    ),
    actor: dict | None = Depends(current_actor_optional),
):
    """Preview a ZIP safely; persist its files only after a separate explicit confirm.

    The preview never creates document records, encrypted objects, write intents or
    mutation audit events. The confirmation request must use the same ZIP bytes and
    Idempotency-Key. Each extracted item is committed through the existing encrypted
    document/write-intent path using a deterministic per-entry idempotency key.
    """
    filename = _safe_original_name(archive_file.filename)
    if Path(filename).suffix.lower() != ".zip":
        await archive_file.close()
        raise HTTPException(415, "فقط بسته ZIP برای پیش‌بررسی پذیرفته می‌شود")
    if archive_file.content_type and archive_file.content_type not in (
        "application/zip",
        "application/x-zip-compressed",
        "application/octet-stream",
    ):
        await archive_file.close()
        raise HTTPException(415, "نوع محتوای بسته ZIP مجاز نیست")

    version_number = _current_contract_version(
        company_id=company_id,
        contract_id=contract_id,
        actor=actor,
    )
    try:
        archive_bytes = await archive_file.read(MAX_DOCUMENT_ARCHIVE_BYTES + 1)
    finally:
        await archive_file.close()

    if not archive_bytes or len(archive_bytes) > MAX_DOCUMENT_ARCHIVE_BYTES:
        raise HTTPException(413, "حجم بسته ZIP باید کمتر از ۵۰ مگابایت باشد")
    archive_sha256 = hashlib.sha256(archive_bytes).hexdigest()
    if confirm:
        _verify_archive_preview_token(
            archive_preview_token,
            company_id=company_id,
            contract_id=contract_id,
            version_number=version_number,
            filename=filename,
            archive_sha256=archive_sha256,
            archive_size_bytes=len(archive_bytes),
            idempotency_key=idempotency_key,
            actor_user_id=int(actor["user_id"]) if actor is not None else None,
        )
    prepared, preview_results = _inspect_contract_document_archive(
        archive_bytes=archive_bytes,
        company_id=company_id,
        actor=actor,
    )
    # The outer ZIP is a transport container and is never persisted. Every
    # accepted extracted file is scanned before preview or confirmation can
    # produce a document write intent.
    scan_status_by_index: dict[int, str] = {}
    for item in prepared:
        scan_status = await run_in_threadpool(
            _scan_document_upload,
            company_id=company_id,
            actor=actor,
            filename=item["filename"],
            data=item["plaintext"],
        )
        item["malware_scan"] = scan_status
        scan_status_by_index[int(item["index"])] = scan_status
    for preview_item in preview_results:
        if preview_item.get("status") == "ready":
            preview_item["malware_scan"] = scan_status_by_index.get(
                int(preview_item["index"]), "unknown"
            )
    rejected_count = sum(
        1 for item in preview_results if item["status"] == "rejected"
    )
    archive_id = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()

    if not confirm:
        preview_token = _create_archive_preview_token(
            company_id=company_id,
            contract_id=contract_id,
            version_number=version_number,
            filename=filename,
            archive_sha256=archive_sha256,
            archive_size_bytes=len(archive_bytes),
            idempotency_key=idempotency_key,
            actor_user_id=int(actor["user_id"]) if actor is not None else None,
        )
        response.status_code = 200
        response.headers["X-Document-Archive-Id"] = archive_id
        return {
            "archive_id": archive_id,
            "preview_token": preview_token,
            "preview_expires_in_seconds": _ARCHIVE_PREVIEW_TTL_SECONDS,
            "archive_sha256": archive_sha256,
            "archive_size_bytes": len(archive_bytes),
            "company_id": company_id,
            "contract_id": contract_id,
            "version_number": version_number,
            "preflight_only": True,
            "confirm_required": True,
            "stored": 0,
            "ready_files": len(prepared),
            "rejected_files": rejected_count,
            "automatic_merge": False,
            "results": preview_results,
        }

    if rejected_count:
        raise HTTPException(
            422,
            "بسته ZIP شامل فایل‌های نامعتبر است؛ پیش از تأیید، فایل‌های ردشده را از بسته خارج کنید",
        )
    if not prepared:
        raise HTTPException(422, "بسته ZIP فایل مجاز قابل ثبت ندارد")

    store = EncryptedDocumentStore()
    created_count = 0
    replayed_count = 0
    failed_count = 0
    results: list[dict[str, Any]] = []

    for item in prepared:
        index = int(item["index"])
        per_file_key = "archive-" + hashlib.sha256(
            f"{idempotency_key}\x00{index}".encode("utf-8")
        ).hexdigest()
        try:
            metadata, intent_id, replayed = _persist_contract_document(
                store=store,
                company_id=company_id,
                contract_id=contract_id,
                version_number=version_number,
                plaintext=item["plaintext"],
                filename=item["filename"],
                media_type=item["media_type"],
                operation_kind="upload",
                idempotency_key=per_file_key,
                actor=actor,
                audit_action="contract.document_uploaded",
                audit_details={
                    "archive_id": archive_id,
                    "archive_sha256": archive_sha256,
                    "archive_position": index,
                    "archive_size": len(prepared),
                    "malware_scan": item.get("malware_scan", "unknown"),
                },
            )
            try:
                duplicate_evidence = _exact_duplicate_document_evidence(
                    company_id=company_id,
                    sha256=metadata["sha256"],
                    exclude_document_id=metadata["id"],
                    actor=actor,
                )
            except Exception:
                LOGGER.exception(
                    "Archive document %s committed but duplicate evidence lookup failed",
                    metadata["id"],
                )
                duplicate_evidence = {
                    "status": "not_checked",
                    "match_type": "sha256",
                    "match_count": None,
                    "matches": [],
                    "truncated": False,
                    "automatic_merge": False,
                }

            status = "replayed" if replayed else "created"
            if replayed:
                replayed_count += 1
            else:
                created_count += 1
            results.append({
                "index": index,
                "archive_path": item["archive_path"],
                "status": status,
                "document": metadata,
                "intent_id": intent_id,
                "duplicate_check": duplicate_evidence,
                "batch_duplicate_of": item["batch_duplicate_of"],
            })
        except HTTPException as exc:
            failed_count += 1
            results.append({
                "index": index,
                "archive_path": item["archive_path"],
                "filename": item["filename"],
                "status": "failed",
                "error": {
                    "status_code": int(exc.status_code),
                    "detail": str(exc.detail),
                },
            })

    response.headers["X-Document-Archive-Id"] = archive_id
    if failed_count:
        response.status_code = 207
    elif replayed_count == len(prepared):
        response.status_code = 200
        response.headers["Idempotency-Replayed"] = "true"
    else:
        response.status_code = 201

    return {
        "archive_id": archive_id,
        "archive_sha256": archive_sha256,
        "company_id": company_id,
        "contract_id": contract_id,
        "version_number": version_number,
        "total_files": len(prepared),
        "created": created_count,
        "replayed": replayed_count,
        "failed": failed_count,
        "complete": failed_count == 0,
        "atomic": False,
        "retry_with_same_idempotency_key": failed_count > 0,
        "automatic_merge": False,
        "results": results,
    }


@router.post("/contracts/{contract_id}/documents/batch")
async def upload_contract_documents_batch(
    contract_id: int,
    response: Response,
    company_id: str = Query(min_length=1, max_length=80),
    files: list[UploadFile] = File(...),
    idempotency_key: str = Header(
        alias="Idempotency-Key", min_length=16, max_length=128
    ),
    preflight_only: bool = Query(default=False),
    actor: dict | None = Depends(current_actor_optional),
):
    """Upload a bounded batch using one durable, independently idempotent intent per file.

    All payloads are validated before the first write. The storage/database boundary
    is not atomic across files; a persistence failure can therefore produce a partial
    batch. Each item has a deterministic key derived from the batch key and its index,
    allowing safe retries with the same file order and bytes.
    """
    if not files:
        raise HTTPException(422, "حداقل یک فایل برای بارگذاری دسته‌ای لازم است")
    if len(files) > MAX_BATCH_DOCUMENTS:
        raise HTTPException(
            413, f"حداکثر تعداد فایل در هر بسته {MAX_BATCH_DOCUMENTS} است"
        )

    version_number = _current_contract_version(
        company_id=company_id, contract_id=contract_id, actor=actor
    )
    prepared: list[dict[str, Any]] = []
    aggregate_bytes = 0
    try:
        for index, upload in enumerate(files):
            filename = _safe_original_name(upload.filename)
            data = await upload.read(MAX_DOCUMENT_BYTES + 1)
            if not data:
                raise HTTPException(
                    422, f"فایل شماره {index + 1} خالی است"
                )
            if len(data) > MAX_DOCUMENT_BYTES:
                raise HTTPException(
                    413, f"حجم فایل شماره {index + 1} از ۱۰ مگابایت بیشتر است"
                )
            aggregate_bytes += len(data)
            if aggregate_bytes > MAX_BATCH_DOCUMENT_BYTES:
                raise HTTPException(
                    413, "حجم مجموع فایل‌های بسته از ۵۰ مگابایت بیشتر است"
                )
            malware_scan = await run_in_threadpool(
                _scan_document_upload,
                company_id=company_id,
                actor=actor,
                filename=filename,
                data=data,
            )
            prepared.append({
                "index": index,
                "filename": filename,
                "plaintext": data,
                "malware_scan": malware_scan,
                "media_type": _detect_media_type(
                    filename, upload.content_type, data
                ),
            })
    finally:
        for upload in files:
            await upload.close()

    batch_id = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
    if preflight_only:
        seen_hashes: dict[str, int] = {}
        preflight_results: list[dict[str, Any]] = []
        for item in prepared:
            digest = hashlib.sha256(item["plaintext"]).hexdigest()
            duplicate_evidence = _exact_duplicate_document_evidence(
                company_id=company_id,
                sha256=digest,
                exclude_document_id="",
                actor=actor,
            )
            first_batch_index = seen_hashes.get(digest)
            if first_batch_index is None:
                seen_hashes[digest] = int(item["index"])
            preflight_results.append({
                "index": int(item["index"]),
                "filename": item["filename"],
                "size_bytes": len(item["plaintext"]),
                "sha256": digest,
                "malware_scan": item.get("malware_scan", "unknown"),
                "duplicate_check": duplicate_evidence,
                "batch_duplicate_of": first_batch_index,
            })
        response.status_code = 200
        response.headers["X-Document-Batch-Id"] = batch_id
        return {
            "batch_id": batch_id,
            "company_id": company_id,
            "contract_id": contract_id,
            "version_number": version_number,
            "preflight_only": True,
            "stored": 0,
            "atomic": True,
            "automatic_merge": False,
            "results": preflight_results,
        }

    store = EncryptedDocumentStore()
    results: list[dict[str, Any]] = []
    created_count = 0
    replayed_count = 0
    failed_count = 0

    for item in prepared:
        index = int(item["index"])
        per_file_key = "batch-" + hashlib.sha256(
            f"{idempotency_key}\x00{index}".encode("utf-8")
        ).hexdigest()
        try:
            metadata, intent_id, replayed = _persist_contract_document(
                store=store,
                company_id=company_id,
                contract_id=contract_id,
                version_number=version_number,
                plaintext=item["plaintext"],
                filename=item["filename"],
                media_type=item["media_type"],
                operation_kind="upload",
                idempotency_key=per_file_key,
                actor=actor,
                audit_action="contract.document_uploaded",
                audit_details={
                    "batch_id": batch_id,
                    "batch_position": index + 1,
                    "batch_size": len(prepared),
                    "malware_scan": item.get("malware_scan", "unknown"),
                },
            )
            try:
                duplicate_evidence = _exact_duplicate_document_evidence(
                    company_id=company_id,
                    sha256=metadata["sha256"],
                    exclude_document_id=metadata["id"],
                    actor=actor,
                )
            except Exception:
                # Persistence is already committed. A secondary evidence lookup
                # must never misreport a saved file as failed or encourage a new key.
                LOGGER.exception(
                    "Batch document %s committed but exact duplicate evidence lookup failed",
                    metadata["id"],
                )
                duplicate_evidence = {
                    "status": "not_checked",
                    "match_type": "sha256",
                    "match_count": None,
                    "matches": [],
                    "truncated": False,
                    "automatic_merge": False,
                }
            status = "replayed" if replayed else "created"
            if replayed:
                replayed_count += 1
            else:
                created_count += 1
            results.append({
                "index": index,
                "status": status,
                "document": metadata,
                "intent_id": intent_id,
                "duplicate_check": duplicate_evidence,
            })
        except HTTPException as exc:
            failed_count += 1
            results.append({
                "index": index,
                "status": "failed",
                "filename": item["filename"],
                "error": {
                    "status_code": int(exc.status_code),
                    "detail": str(exc.detail),
                },
            })

    response.headers["X-Document-Batch-Id"] = batch_id
    if failed_count:
        response.status_code = 207
    elif replayed_count == len(prepared):
        response.status_code = 200
        response.headers["Idempotency-Replayed"] = "true"
    else:
        response.status_code = 201
    return {
        "batch_id": batch_id,
        "company_id": company_id,
        "contract_id": contract_id,
        "version_number": version_number,
        "total_files": len(prepared),
        "created": created_count,
        "replayed": replayed_count,
        "failed": failed_count,
        "complete": failed_count == 0,
        "atomic": False,
        "retry_with_same_idempotency_key": failed_count > 0,
        "results": results,
    }


@router.post("/contracts/{contract_id}/documents", status_code=201)
async def upload_contract_document(
    contract_id: int,
    response: Response,
    company_id: str = Query(min_length=1, max_length=80),
    file: UploadFile = File(...),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
    actor: dict | None = Depends(current_actor_optional),
):
    filename = _safe_original_name(file.filename)
    data = await file.read(MAX_DOCUMENT_BYTES + 1)
    if not data:
        raise HTTPException(422, "فایل خالی قابل بارگذاری نیست")
    if len(data) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, "حداکثر حجم مجاز هر سند ۱۰ مگابایت است")
    version_number = _current_contract_version(
        company_id=company_id, contract_id=contract_id, actor=actor
    )
    malware_scan = await run_in_threadpool(
        _scan_document_upload,
        company_id=company_id,
        actor=actor,
        filename=filename,
        data=data,
    )
    media_type = _detect_media_type(filename, file.content_type, data)
    store = EncryptedDocumentStore()
    metadata, intent_id, replayed = _persist_contract_document(
        store=store,
        company_id=company_id,
        contract_id=contract_id,
        version_number=version_number,
        plaintext=data,
        filename=filename,
        media_type=media_type,
        operation_kind="upload",
        idempotency_key=idempotency_key,
        actor=actor,
        audit_action="contract.document_uploaded",
        audit_details={"malware_scan": malware_scan},
    )
    if response is not None:
        response.headers["X-Document-Write-Intent"] = intent_id
        if replayed:
            response.headers["Idempotency-Replayed"] = "true"
    return metadata


def _require_empty_placeholder_acknowledgement(
    *,
    contract_data: dict,
    template_data: dict,
    body_snapshot: str,
    acknowledged: bool,
) -> list[str]:
    """Require an explicit per-generation acknowledgement for known blank fields.

    This does not infer legal requiredness. It only makes the existing preflight
    warning enforceable for direct API callers as well as the browser UI.
    """
    context = template_context(contract_data, template_data)
    inspection = inspect_template_placeholders(body_snapshot, context)
    empty_fields = inspection["empty_fields"]
    if empty_fields and not acknowledged:
        names = "، ".join(empty_fields)
        raise HTTPException(
            409,
            "پیش‌بررسی نشان می‌دهد مقدار این جای‌نگهدارهای شناخته‌شده خالی است: "
            + names
            + "؛ پس از بازبینی آگاهانه، درخواست را با "
            "acknowledge_empty_fields=true تکرار کنید",
        )
    return empty_fields


@router.get("/contracts/{contract_id}/documents/template-preflight")
def inspect_contract_template_preflight(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    """Report blank/unsupported placeholders for the exact published template snapshot.

    This is advisory only for empty known fields. Requiredness is deliberately not
    inferred from contract type/category until an approved, versioned template policy
    exists. No contract values or source template body are returned.
    """
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        contract = db.execute(
            """SELECT c.*,cv.title_snapshot,cv.body_snapshot,cv.metadata_snapshot_json
               FROM contracts c
               JOIN contract_versions cv
                 ON cv.contract_id=c.id AND cv.version_number=c.current_version
               WHERE c.id=? AND c.company_id=?""",
            (contract_id, company_id),
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
        if contract["status"] != "draft" or contract["archive_status"] != "active":
            raise HTTPException(409, "پیش‌بررسی تولید سند فقط برای پیش‌نویس فعال مجاز است")
        if contract["approved_version"] is not None:
            raise HTTPException(409, "برای نسخه‌ای که سابقه تأیید دارد، ابتدا نسخه اصلاحی مستقل ایجاد کنید")

        template_id = contract["source_template_id"]
        template_version = contract["source_template_version"]
        if template_id is None or template_version is None:
            raise HTTPException(409, "این قرارداد به نسخه منتشرشده یک الگوی مشخص متصل نیست")

        source = db.execute(
            """SELECT t.code,t.scope,t.owner_user_id,
                      v.version_number,v.name_snapshot,v.body_snapshot,
                      v.category_snapshot,v.status,v.published_at
               FROM contract_templates t
               JOIN contract_template_versions v
                 ON v.company_id=t.company_id AND v.template_id=t.id
               WHERE t.company_id=? AND t.id=? AND v.version_number=?""",
            (company_id, template_id, template_version),
        ).fetchone()
        if (
            source is None
            or source["status"] not in ("PUBLISHED", "RETIRED")
            or source["published_at"] is None
        ):
            raise HTTPException(409, "نسخه مبنای الگو، سابقه انتشار معتبر ندارد")
        if source["scope"] == "personal":
            if actor is None or source["owner_user_id"] is None:
                raise HTTPException(404, "الگوی شخصی قرارداد یافت نشد")
            if int(actor["user_id"]) != int(source["owner_user_id"]):
                raise HTTPException(404, "الگوی شخصی قرارداد یافت نشد")
        if contract["body_snapshot"] != source["body_snapshot"]:
            raise HTTPException(409, "متن نسخه قرارداد با Snapshot الگوی مبنا یکسان نیست")

        template_data = {
            "code": source["code"],
            "name_snapshot": source["name_snapshot"],
            "category_snapshot": source["category_snapshot"],
            "version_number": source["version_number"],
        }
        contract_data = _contract_context_from_version_snapshot(dict(contract))
        context = template_context(contract_data, template_data)
        inspection = inspect_template_placeholders(contract["body_snapshot"], context)

    warnings = []
    if inspection["empty_fields"]:
        warnings.append(
            "مقدار بعضی جای‌نگهدارهای شناخته‌شده خالی است؛ تولید فقط پس از تأیید آگاهانه ادامه می‌یابد و مقدارها در خروجی خالی می‌مانند."
        )
    if not inspection["can_generate"]:
        warnings.append(
            "الگو دارای جای‌نگهدار پشتیبانی‌نشده، ساختار ناقص یا حجم بیش از حد مجاز است؛ تولید سند باید اصلاح شود."
        )
    if not inspection["empty_fields"] and inspection["can_generate"]:
        warnings.append("جای‌نگهدار شناخته‌شده خالی شناسایی نشد.")

    status = (
        "blocked" if not inspection["can_generate"]
        else "warning" if inspection["empty_fields"]
        else "ready"
    )
    return {
        "contract_id": contract_id,
        "company_id": company_id,
        "contract_version": int(contract["current_version"]),
        "template_id": int(template_id),
        "template_version": int(template_version),
        "status": status,
        "requiredness_assessed": False,
        "requiredness_policy": "not_configured",
        "empty_fields_are_blocking": False,
        "acknowledgement_required": bool(inspection["empty_fields"]),
        "warnings": warnings,
        **inspection,
    }


@router.post("/contracts/{contract_id}/documents/generate-docx", status_code=201)
def generate_contract_docx(
    contract_id: int,
    response: Response,
    company_id: str = Query(min_length=1, max_length=80),
    expected_current_version: int | None = Query(default=None, ge=1),
    acknowledge_empty_fields: bool = Query(default=False),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
    actor: dict | None = Depends(current_actor_optional),
):
    """Generate an encrypted draft DOCX from an immutable published template snapshot."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        contract = db.execute(
            """SELECT c.*,cv.title_snapshot,cv.body_snapshot,cv.metadata_snapshot_json,cv.created_by AS version_created_by
               FROM contracts c
               JOIN contract_versions cv
                 ON cv.contract_id=c.id AND cv.version_number=c.current_version
               WHERE c.id=? AND c.company_id=?"""
            + (" FOR UPDATE OF c" if is_postgres() else ""),
            (contract_id, company_id),
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
        if (
            expected_current_version is not None
            and expected_current_version != int(contract["current_version"])
        ):
            raise HTTPException(
                409,
                "نسخه قرارداد پس از پیش‌بررسی تغییر کرده است؛ اطلاعات را تازه‌سازی و پیش‌بررسی را دوباره اجرا کنید",
            )
        if contract["status"] != "draft" or contract["archive_status"] != "active":
            raise HTTPException(409, "تولید سند اولیه فقط برای پیش‌نویس فعال و ارسال‌نشده مجاز است")
        if contract["approved_version"] is not None:
            raise HTTPException(409, "برای نسخه‌ای که سابقه تأیید دارد، ابتدا نسخه اصلاحی مستقل ایجاد کنید")
        template_id = contract["source_template_id"]
        template_version = contract["source_template_version"]
        if template_id is None or template_version is None:
            raise HTTPException(409, "این قرارداد به نسخه منتشرشده یک الگوی مشخص متصل نیست")

        source = db.execute(
            """SELECT t.code,t.scope,t.owner_user_id,
                      v.version_number,v.name_snapshot,v.body_snapshot,
                      v.category_snapshot,v.status,v.published_at
               FROM contract_templates t
               JOIN contract_template_versions v
                 ON v.company_id=t.company_id AND v.template_id=t.id
               WHERE t.company_id=? AND t.id=? AND v.version_number=?""",
            (company_id, template_id, template_version),
        ).fetchone()
        if source is None or source["status"] not in ("PUBLISHED", "RETIRED") or source["published_at"] is None:
            raise HTTPException(409, "نسخه مبنای الگو، سابقه انتشار معتبر ندارد")
        if source["scope"] == "personal":
            if actor is None or source["owner_user_id"] is None:
                raise HTTPException(404, "الگوی شخصی قرارداد یافت نشد")
            if int(actor["user_id"]) != int(source["owner_user_id"]):
                raise HTTPException(404, "الگوی شخصی قرارداد یافت نشد")
        if contract["body_snapshot"] != source["body_snapshot"]:
            raise HTTPException(409, "متن نسخه قرارداد با Snapshot الگوی مبنا یکسان نیست")

        template_data = {
            "code": source["code"],
            "name_snapshot": source["name_snapshot"],
            "category_snapshot": source["category_snapshot"],
            "version_number": source["version_number"],
        }
        contract_data = _contract_context_from_version_snapshot(dict(contract))
        empty_placeholder_fields = _require_empty_placeholder_acknowledgement(
            contract_data=contract_data,
            template_data=template_data,
            body_snapshot=contract["body_snapshot"],
            acknowledged=acknowledge_empty_fields,
        )
        try:
            generated = render_contract_docx(
                contract=contract_data,
                template=template_data,
                body_snapshot=contract["body_snapshot"],
            )
        except TemplateRenderError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not generated:
            raise HTTPException(500, "تولید سند Word خروجی خالی ایجاد کرد")
        if len(generated) > MAX_DOCUMENT_BYTES:
            raise HTTPException(413, "حجم سند تولیدشده از سقف ۱۰ مگابایت بیشتر است")
        if not generated.startswith(b"PK\x03\x04"):
            raise HTTPException(500, "ساختار فایل DOCX تولیدشده معتبر نیست")

        filename_token = re.sub(r"[^A-Za-z0-9._-]+", "_", str(contract["contract_number"]))
        filename_token = filename_token.strip("._-")[:80] or f"contract-{contract_id}"
        filename = f"HoldingSmart_{filename_token}_v{contract['current_version']}_draft.docx"
        version_number = int(contract["current_version"])
        template_version_number = int(template_version)

    malware_scan = _scan_generated_document(
        company_id=company_id, actor=actor, filename=filename, data=generated
    )
    metadata, intent_id, replayed = _persist_contract_document(
        store=EncryptedDocumentStore(),
        company_id=company_id,
        contract_id=contract_id,
        version_number=version_number,
        plaintext=generated,
        filename=filename,
        media_type=MIME_BY_EXTENSION[".docx"][0],
        operation_kind="generate_docx",
        idempotency_key=idempotency_key,
        actor=actor,
        audit_action="contract.document_generated",
        audit_details={
            "template_id": int(template_id),
            "template_version": template_version_number,
            "format": "docx",
            "malware_scan": malware_scan,
            "draft_only": True,
            "empty_placeholder_count": len(empty_placeholder_fields),
            "empty_placeholder_acknowledged": bool(empty_placeholder_fields and acknowledge_empty_fields),
        },
    )
    response.headers["X-Document-Write-Intent"] = intent_id
    if replayed:
        response.headers["Idempotency-Replayed"] = "true"
    return metadata


@router.post("/contracts/{contract_id}/documents/generate-pdf", status_code=201)
def generate_contract_pdf(
    contract_id: int,
    response: Response,
    company_id: str = Query(min_length=1, max_length=80),
    expected_current_version: int | None = Query(default=None, ge=1),
    acknowledge_empty_fields: bool = Query(default=False),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
    actor: dict | None = Depends(current_actor_optional),
):
    """Generate and encrypt an RTL PDF from the exact published template snapshot."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        contract = db.execute(
            """SELECT c.*,cv.title_snapshot,cv.body_snapshot,cv.metadata_snapshot_json,cv.created_by AS version_created_by
               FROM contracts c
               JOIN contract_versions cv
                 ON cv.contract_id=c.id AND cv.version_number=c.current_version
               WHERE c.id=? AND c.company_id=?"""
            + (" FOR UPDATE OF c" if is_postgres() else ""),
            (contract_id, company_id),
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")
        if (
            expected_current_version is not None
            and expected_current_version != int(contract["current_version"])
        ):
            raise HTTPException(
                409,
                "نسخه قرارداد پس از پیش‌بررسی تغییر کرده است؛ اطلاعات را تازه‌سازی و پیش‌بررسی را دوباره اجرا کنید",
            )
        if contract["status"] != "draft" or contract["archive_status"] != "active":
            raise HTTPException(409, "تولید سند اولیه فقط برای پیش‌نویس فعال و ارسال‌نشده مجاز است")
        if contract["approved_version"] is not None:
            raise HTTPException(409, "برای نسخه‌ای که سابقه تأیید دارد، ابتدا نسخه اصلاحی مستقل ایجاد کنید")
        template_id = contract["source_template_id"]
        template_version = contract["source_template_version"]
        if template_id is None or template_version is None:
            raise HTTPException(409, "این قرارداد به نسخه منتشرشده یک الگوی مشخص متصل نیست")

        source = db.execute(
            """SELECT t.code,t.scope,t.owner_user_id,
                      v.version_number,v.name_snapshot,v.body_snapshot,
                      v.category_snapshot,v.status,v.published_at
               FROM contract_templates t
               JOIN contract_template_versions v
                 ON v.company_id=t.company_id AND v.template_id=t.id
               WHERE t.company_id=? AND t.id=? AND v.version_number=?""",
            (company_id, template_id, template_version),
        ).fetchone()
        if source is None or source["status"] not in ("PUBLISHED", "RETIRED") or source["published_at"] is None:
            raise HTTPException(409, "نسخه مبنای الگو، سابقه انتشار معتبر ندارد")
        if source["scope"] == "personal":
            if actor is None or source["owner_user_id"] is None:
                raise HTTPException(404, "الگوی شخصی قرارداد یافت نشد")
            if int(actor["user_id"]) != int(source["owner_user_id"]):
                raise HTTPException(404, "الگوی شخصی قرارداد یافت نشد")
        if contract["body_snapshot"] != source["body_snapshot"]:
            raise HTTPException(409, "متن نسخه قرارداد با Snapshot الگوی مبنا یکسان نیست")

        template_data = {
            "code": source["code"],
            "name_snapshot": source["name_snapshot"],
            "category_snapshot": source["category_snapshot"],
            "version_number": source["version_number"],
        }
        contract_data = _contract_context_from_version_snapshot(dict(contract))
        empty_placeholder_fields = _require_empty_placeholder_acknowledgement(
            contract_data=contract_data,
            template_data=template_data,
            body_snapshot=contract["body_snapshot"],
            acknowledged=acknowledge_empty_fields,
        )
        try:
            generated = render_contract_pdf(
                contract=contract_data,
                template=template_data,
                body_snapshot=contract["body_snapshot"],
            )
        except TemplateRenderError as exc:
            raise HTTPException(422, str(exc)) from exc
        except PdfTextShapingDependencyError as exc:
            # Missing renderer dependencies are an unavailable service capability,
            # not an internal rendering defect. Fail before any document intent or
            # encrypted object is written so the caller can retry after deployment repair.
            raise HTTPException(
                503,
                f"سرویس تولید PDF فارسی آماده نیست؛ بسته {exc.distribution} نصب نیست. "
                "وابستگی‌های arabic-reshaper و python-bidi را نصب کنید",
            ) from exc
        except RuntimeError as exc:
            raise HTTPException(500, str(exc)) from exc
        if not generated:
            raise HTTPException(500, "تولید سند PDF خروجی خالی ایجاد کرد")
        if len(generated) > MAX_DOCUMENT_BYTES:
            raise HTTPException(413, "حجم سند تولیدشده از سقف ۱۰ مگابایت بیشتر است")
        if not generated.startswith(b"%PDF-") or not generated.rstrip().endswith(b"%%EOF"):
            raise HTTPException(500, "ساختار فایل PDF تولیدشده معتبر نیست")

        filename_token = re.sub(r"[^A-Za-z0-9._-]+", "_", str(contract["contract_number"]))
        filename_token = filename_token.strip("._-")[:80] or f"contract-{contract_id}"
        filename = f"HoldingSmart_{filename_token}_v{contract['current_version']}_draft.pdf"
        version_number = int(contract["current_version"])
        template_version_number = int(template_version)

    malware_scan = _scan_generated_document(
        company_id=company_id, actor=actor, filename=filename, data=generated
    )
    metadata, intent_id, replayed = _persist_contract_document(
        store=EncryptedDocumentStore(),
        company_id=company_id,
        contract_id=contract_id,
        version_number=version_number,
        plaintext=generated,
        filename=filename,
        media_type=MIME_BY_EXTENSION[".pdf"][0],
        operation_kind="generate_pdf",
        idempotency_key=idempotency_key,
        actor=actor,
        audit_action="contract.document_generated",
        audit_details={
            "template_id": int(template_id),
            "template_version": template_version_number,
            "format": "pdf",
            "malware_scan": malware_scan,
            "draft_only": True,
            "empty_placeholder_count": len(empty_placeholder_fields),
            "empty_placeholder_acknowledged": bool(empty_placeholder_fields and acknowledge_empty_fields),
        },
    )
    response.headers["X-Document-Write-Intent"] = intent_id
    if replayed:
        response.headers["Idempotency-Replayed"] = "true"
    return metadata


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

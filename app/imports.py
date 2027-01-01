"""Tenant-scoped, encrypted and append-only CSV/XLSX supplier import workflow.

CSV and bounded XLSX uploads share the same preview, duplicate-decision, audit,
commit and idempotency pipeline. The original source and each parsed row payload
are retained encrypted with the application's document AES-256-GCM key.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import secrets
import sqlite3
import stat
import unicodedata
import uuid
import zipfile
from typing import Any, Literal
from datetime import date, datetime

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from urllib.parse import quote
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .audit import write_audit_fail_closed as write_audit
from .auth import authorize_company, current_actor_optional
from .commercial import SupplierCreate
from .database import connect, is_postgres
from .documents import _document_key

router = APIRouter(prefix="/api/imports", tags=["controlled-imports"])

MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 500
MAX_XLSX_ZIP_ENTRIES = 128
MAX_XLSX_UNCOMPRESSED_BYTES = 16 * 1024 * 1024
MAX_XLSX_MEMBER_BYTES = 8 * 1024 * 1024
MAX_XLSX_COMPRESSION_RATIO = 100
MAX_XLSX_COLUMNS = 20
ROW_MAGIC = b"HSIMP1"
SOURCE_MAGIC = b"HSIMF1"
ENTITY_TYPE = "supplier"

_FIELD_LIMITS = {
    "supplier_code": 80,
    "name": 240,
    "national_id": 80,
    "contact_name": 160,
    "email": 254,
    "phone": 40,
}
_HEADER_ALIASES = {
    "suppliercode": "supplier_code",
    "code": "supplier_code",
    "کدتامینکننده": "supplier_code",
    "کدتأمینکننده": "supplier_code",
    "کدسپاری": "supplier_code",
    "name": "name",
    "suppliername": "name",
    "نام": "name",
    "نامتامینکننده": "name",
    "نامتأمینکننده": "name",
    "nationalid": "national_id",
    "nationalcode": "national_id",
    "شناسهملی": "national_id",
    "کدملی": "national_id",
    "contactname": "contact_name",
    "contact": "contact_name",
    "نامرابط": "contact_name",
    "ایمیرابط": "contact_name",
    "email": "email",
    "mail": "email",
    "ایمیل": "email",
    "پستالکترونیک": "email",
    "phone": "phone",
    "telephone": "phone",
    "mobile": "phone",
    "تلفن": "phone",
    "شمارهتماس": "phone",
}


class ImportDecisionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    row_number: int = Field(ge=2, le=MAX_IMPORT_ROWS + 1)
    decision: Literal["create", "skip"]


class ImportDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decisions: list[ImportDecisionItem] = Field(min_length=1, max_length=MAX_IMPORT_ROWS)

    @field_validator("decisions")
    @classmethod
    def unique_rows(cls, values: list[ImportDecisionItem]) -> list[ImportDecisionItem]:
        row_numbers = [item.row_number for item in values]
        if len(set(row_numbers)) != len(row_numbers):
            raise ValueError("شماره ردیف در تصمیم‌ها نباید تکراری باشد")
        return values


class ImportCommitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    expected_row_count: int = Field(ge=1, le=MAX_IMPORT_ROWS)


def _header_token(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value or "")
    normalized = normalized.translate(str.maketrans({"ي": "ی", "ك": "ک"}))
    return "".join(
        character
        for character in normalized.lower()
        if character.isalnum()
        and unicodedata.category(character) not in {"Mn", "Cf"}
    )


def _safe_filename(value: str | None) -> str:
    filename = (value or "supplier-import.csv").replace("\\", "/").split("/")[-1]
    filename = "".join(
        character
        for character in filename
        if character.isprintable() and character not in "\r\n\t"
    ).strip(" .")
    return (filename or "supplier-import.csv")[:160]


def _json_timestamp(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _row_aad(company_id: str, batch_id: str, row_number: int) -> bytes:
    return f"holding-smart-import-v1:{company_id}:{batch_id}:{row_number}".encode(
        "utf-8"
    )


def _source_aad(company_id: str, batch_id: str) -> bytes:
    return f"holding-smart-import-source-v1:{company_id}:{batch_id}".encode("utf-8")


def _encrypt_source(*, company_id: str, batch_id: str, content: bytes) -> bytes:
    nonce = secrets.token_bytes(12)
    encrypted = AESGCM(_document_key()).encrypt(
        nonce, content, _source_aad(company_id, batch_id)
    )
    return SOURCE_MAGIC + nonce + encrypted


def _decrypt_source(*, company_id: str, batch_id: str, ciphertext: bytes) -> bytes:
    if not ciphertext or not ciphertext.startswith(SOURCE_MAGIC):
        raise HTTPException(500, "ساختار فایل منبع رمزگذاری‌شده معتبر نیست")
    offset = len(SOURCE_MAGIC)
    nonce = ciphertext[offset : offset + 12]
    encrypted = ciphertext[offset + 12 :]
    try:
        return AESGCM(_document_key()).decrypt(
            nonce, encrypted, _source_aad(company_id, batch_id)
        )
    except Exception as exc:
        raise HTTPException(500, "اعتبارسنجی فایل منبع واردسازی ناموفق بود") from exc


def _encrypt_row(
    *, company_id: str, batch_id: str, row_number: int, payload: dict[str, Any]
) -> bytes:
    nonce = secrets.token_bytes(12)
    encrypted = AESGCM(_document_key()).encrypt(
        nonce, _canonical_json(payload), _row_aad(company_id, batch_id, row_number)
    )
    return ROW_MAGIC + nonce + encrypted


def _decrypt_row(
    *, company_id: str, batch_id: str, row_number: int, ciphertext: bytes
) -> dict[str, Any]:
    if not ciphertext or not ciphertext.startswith(ROW_MAGIC):
        raise HTTPException(500, "ساختار ردیف رمزگذاری‌شده معتبر نیست")
    offset = len(ROW_MAGIC)
    nonce = ciphertext[offset : offset + 12]
    encrypted = ciphertext[offset + 12 :]
    try:
        plaintext = AESGCM(_document_key()).decrypt(
            nonce, encrypted, _row_aad(company_id, batch_id, row_number)
        )
        payload = json.loads(plaintext.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(500, "اعتبارسنجی رمزنگاری ردیف واردسازی ناموفق بود") from exc
    if not isinstance(payload, dict):
        raise HTTPException(500, "محتوای ردیف واردسازی معتبر نیست")
    return payload


def initialize_imports() -> None:
    """Create the local append-only import ledger; PostgreSQL uses migration 044."""
    if is_postgres():
        return
    with connect() as db:
        db.executescript(
            """
            CREATE INDEX IF NOT EXISTS ix_suppliers_company_national_id
                ON suppliers(company_id,national_id) WHERE national_id<>'';

            CREATE TABLE IF NOT EXISTS import_batches (
                batch_id TEXT PRIMARY KEY CHECK(length(batch_id)=32),
                company_id TEXT NOT NULL,
                entity_type TEXT NOT NULL CHECK(entity_type='supplier'),
                source_filename TEXT NOT NULL,
                source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
                source_ciphertext BLOB NOT NULL,
                source_size_bytes INTEGER NOT NULL
                    CHECK(source_size_bytes BETWEEN 1 AND 2097152),
                row_count INTEGER NOT NULL CHECK(row_count BETWEEN 1 AND 500),
                actor_id TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(batch_id,company_id)
            );

            CREATE TABLE IF NOT EXISTS import_batch_rows (
                batch_id TEXT NOT NULL,
                company_id TEXT NOT NULL,
                row_number INTEGER NOT NULL CHECK(row_number BETWEEN 2 AND 501),
                row_sha256 TEXT NOT NULL CHECK(length(row_sha256)=64),
                payload_ciphertext BLOB NOT NULL,
                validation_errors_json TEXT NOT NULL DEFAULT '[]',
                duplicate_kind TEXT CHECK(
                    duplicate_kind IS NULL
                    OR duplicate_kind IN ('supplier_code','national_id')
                ),
                duplicate_matches_json TEXT NOT NULL DEFAULT '[]',
                duplicate_source_row INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(batch_id,row_number),
                UNIQUE(batch_id,company_id,row_number),
                FOREIGN KEY(batch_id,company_id)
                    REFERENCES import_batches(batch_id,company_id) ON DELETE RESTRICT
            );
            CREATE INDEX IF NOT EXISTS ix_import_batch_rows_company_batch
                ON import_batch_rows(company_id,batch_id,row_number);

            CREATE TABLE IF NOT EXISTS import_batch_decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT NOT NULL,
                company_id TEXT NOT NULL,
                row_number INTEGER NOT NULL,
                revision INTEGER NOT NULL CHECK(revision>0),
                decision TEXT NOT NULL CHECK(decision IN ('create','skip')),
                actor_id TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(batch_id,row_number,revision),
                FOREIGN KEY(batch_id,company_id,row_number)
                    REFERENCES import_batch_rows(batch_id,company_id,row_number)
                    ON DELETE RESTRICT
            );
            CREATE INDEX IF NOT EXISTS ix_import_batch_decisions_latest
                ON import_batch_decisions(batch_id,row_number,revision DESC);

            CREATE TABLE IF NOT EXISTS import_batch_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT NOT NULL,
                company_id TEXT NOT NULL,
                row_number INTEGER NOT NULL,
                outcome TEXT NOT NULL CHECK(
                    outcome IN ('created','skipped','invalid','failed')
                ),
                entity_id TEXT,
                error_code TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(batch_id,row_number),
                FOREIGN KEY(batch_id,company_id,row_number)
                    REFERENCES import_batch_rows(batch_id,company_id,row_number)
                    ON DELETE RESTRICT
            );
            CREATE INDEX IF NOT EXISTS ix_import_batch_results_company_batch
                ON import_batch_results(company_id,batch_id,row_number);

            CREATE TABLE IF NOT EXISTS import_batch_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT NOT NULL,
                company_id TEXT NOT NULL,
                event_type TEXT NOT NULL CHECK(event_type IN ('committed','cancelled')),
                actor_id TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(batch_id,company_id)
                    REFERENCES import_batches(batch_id,company_id) ON DELETE RESTRICT
            );
            CREATE UNIQUE INDEX IF NOT EXISTS uq_import_batch_single_terminal_event
                ON import_batch_events(batch_id);

            CREATE TRIGGER IF NOT EXISTS prevent_import_batches_update
            BEFORE UPDATE ON import_batches
            BEGIN
                SELECT RAISE(ABORT,'import batch source metadata is immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS prevent_import_batches_delete
            BEFORE DELETE ON import_batches
            BEGIN
                SELECT RAISE(ABORT,'import batch history is immutable');
            END;

            CREATE TRIGGER IF NOT EXISTS prevent_import_batch_rows_update
            BEFORE UPDATE ON import_batch_rows
            BEGIN
                SELECT RAISE(ABORT,'import batch preview rows are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS prevent_import_batch_rows_delete
            BEFORE DELETE ON import_batch_rows
            BEGIN
                SELECT RAISE(ABORT,'import batch preview rows are immutable');
            END;

            CREATE TRIGGER IF NOT EXISTS prevent_import_batch_decisions_update
            BEFORE UPDATE ON import_batch_decisions
            BEGIN
                SELECT RAISE(ABORT,'import decisions are append-only');
            END;
            CREATE TRIGGER IF NOT EXISTS prevent_import_batch_decisions_delete
            BEFORE DELETE ON import_batch_decisions
            BEGIN
                SELECT RAISE(ABORT,'import decisions are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS prevent_import_batch_results_update
            BEFORE UPDATE ON import_batch_results
            BEGIN
                SELECT RAISE(ABORT,'import results are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS prevent_import_batch_results_delete
            BEFORE DELETE ON import_batch_results
            BEGIN
                SELECT RAISE(ABORT,'import results are immutable');
            END;

            CREATE TRIGGER IF NOT EXISTS prevent_import_batch_events_update
            BEFORE UPDATE ON import_batch_events
            BEGIN
                SELECT RAISE(ABORT,'import batch events are append-only');
            END;
            CREATE TRIGGER IF NOT EXISTS prevent_import_batch_events_delete
            BEFORE DELETE ON import_batch_events
            BEGIN
                SELECT RAISE(ABORT,'import batch events are append-only');
            END;
            """
        )


def _normalize_values(raw: dict[str, str], company_id: str) -> tuple[dict[str, str], list[str]]:
    values = {
        field: (raw.get(field) or "").strip()
        for field in _FIELD_LIMITS
    }
    errors: list[str] = []
    for field, value in values.items():
        if not value:
            continue
        formula_prefix = value[0] in "=+-@"
        # A leading plus is a valid international phone prefix only when the
        # remainder is phone syntax; do not allow formula-like phone payloads.
        if field == "phone" and value.startswith("+") and re.fullmatch(r"\+[0-9\s().-]+", value):
            formula_prefix = False
        if formula_prefix:
            errors.append(f"فیلد {field} با نویسهٔ اجرایی مجاز نیست")
    if values["email"] and not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+", values["email"]
    ):
        errors.append("قالب ایمیل معتبر نیست")
    for field, max_length in _FIELD_LIMITS.items():
        if len(values[field]) > max_length:
            errors.append(f"طول فیلد {field} بیش از حد مجاز است")
    try:
        validated = SupplierCreate(
            company_id=company_id,
            **values,
        )
        normalized = validated.model_dump(mode="json")
    except ValidationError as exc:
        normalized = {"company_id": company_id, **values}
        for issue in exc.errors():
            field = str(issue["loc"][0]) if issue.get("loc") else "row"
            if field == "company_id":
                errors.append("شناسه شرکت معتبر نیست")
            elif field == "supplier_code":
                errors.append("کد تأمین‌کننده الزامی یا نامعتبر است")
            elif field == "name":
                errors.append("نام تأمین‌کننده الزامی یا نامعتبر است")
            else:
                errors.append(f"مقدار فیلد {field} معتبر نیست")
    return normalized, list(dict.fromkeys(errors))


def _parse_csv(
    content: bytes, *, company_id: str
) -> list[dict[str, Any]]:
    if not content:
        raise HTTPException(422, "فایل CSV خالی است")
    try:
        decoded = content.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            422, "فایل باید با UTF-8 یا UTF-8-BOM ذخیره شده باشد"
        ) from exc
    if "\x00" in decoded:
        raise HTTPException(422, "فایل CSV شامل نویسهٔ صفر نامعتبر است")

    try:
        reader = csv.DictReader(io.StringIO(decoded, newline=""))
        if not reader.fieldnames:
            raise HTTPException(422, "سطر عنوان ستون‌ها در CSV وجود ندارد")
        canonical_headers: list[str] = []
        unknown: list[str] = []
        for header in reader.fieldnames:
            token = _header_token(header or "")
            canonical = _HEADER_ALIASES.get(token)
            if canonical is None:
                unknown.append((header or "")[:80])
            canonical_headers.append(canonical or "")
        if unknown:
            raise HTTPException(
                422,
                {"message": "ستون ناشناخته در فایل CSV وجود دارد", "columns": unknown},
            )
        if len(set(canonical_headers)) != len(canonical_headers):
            raise HTTPException(422, "عنوان یک ستون بیش از یک بار تکرار شده است")
        required = {"supplier_code", "name"}
        if not required.issubset(set(canonical_headers)):
            raise HTTPException(
                422, "ستون‌های الزامی کد تأمین‌کننده و نام تأمین‌کننده باید وجود داشته باشند"
            )

        parsed: list[dict[str, Any]] = []
        for row_number, source in enumerate(reader, start=2):
            if row_number > MAX_IMPORT_ROWS + 1:
                raise HTTPException(
                    413, f"تعداد ردیف‌های فایل نباید از {MAX_IMPORT_ROWS} بیشتر باشد"
                )
            if source is None:
                continue
            extra_values = source.get(None)
            raw = {
                canonical: (source.get(header) or "").strip()
                for header, canonical in zip(reader.fieldnames, canonical_headers)
            }
            if not any(raw.values()) and not extra_values:
                continue
            normalized, errors = _normalize_values(raw, company_id)
            if extra_values:
                errors.append("تعداد ستون‌های این ردیف با عنوان ستون‌ها مطابقت ندارد")
            row_material = _canonical_json(raw)
            parsed.append(
                {
                    "row_number": row_number,
                    "raw": raw,
                    "normalized": normalized,
                    "row_sha256": hashlib.sha256(row_material).hexdigest(),
                    "validation_errors": list(dict.fromkeys(errors)),
                    "duplicate_kind": None,
                    "duplicate_matches": [],
                    "duplicate_source_row": None,
                }
            )
        if not parsed:
            raise HTTPException(422, "هیچ ردیف داده‌ای در فایل CSV یافت نشد")
        if len(parsed) > MAX_IMPORT_ROWS:
            raise HTTPException(
                413, f"تعداد ردیف‌های فایل نباید از {MAX_IMPORT_ROWS} بیشتر باشد"
            )
        return parsed
    except csv.Error as exc:
        raise HTTPException(422, "ساختار CSV قابل پردازش نیست") from exc




def _xlsx_cell_text(cell) -> str:
    """Convert a bounded worksheet cell to a locale-neutral CSV field."""
    value = cell.value
    if value is None:
        return ""
    if cell.data_type == "f":
        raise HTTPException(
            422,
            "فرمول در فایل Excel مجاز نیست؛ سلول‌ها را به مقدار ثابت تبدیل و دوباره بارگذاری کنید.",
        )
    if cell.data_type == "e":
        raise HTTPException(422, "سلول دارای خطای Excel است و قابل واردسازی نیست")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, float):
        text = str(int(value)) if value.is_integer() else format(value, ".15g")
    else:
        text = str(value)

    # Honor an explicit Excel zero-mask (for example 000000) for integer identifiers.
    number_format = str(getattr(cell, "number_format", "") or "")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if re.fullmatch(r"0{2,}", number_format) and float(value).is_integer():
            text = text.zfill(len(number_format))
    return text


def _parse_xlsx(content: bytes, *, company_id: str) -> list[dict[str, Any]]:
    """Parse one small, unambiguous XLSX sheet into the existing safe CSV pipeline."""
    if not content:
        raise HTTPException(422, "فایل Excel خالی است")
    try:
        with zipfile.ZipFile(io.BytesIO(content), "r") as archive:
            entries = archive.infolist()
            if not entries or len(entries) > MAX_XLSX_ZIP_ENTRIES:
                raise HTTPException(413, "تعداد اجزای داخلی فایل Excel بیش از حد مجاز است")
            total_uncompressed = 0
            names = set()
            for info in entries:
                normalized_name = info.filename
                parts = normalized_name.rstrip("/").split("/")
                file_mode = (info.external_attr >> 16) & 0o170000
                if (
                    not normalized_name
                    or "\\" in normalized_name
                    or normalized_name.startswith("/")
                    or any(part in {"", ".", ".."} for part in parts)
                    or (parts and ":" in parts[0])
                    or file_mode == stat.S_IFLNK
                    or info.flag_bits & 0x1
                    or info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                    or normalized_name in names
                ):
                    raise HTTPException(422, "ساختار ZIP داخلی فایل Excel ایمن نیست")
                lowered = normalized_name.lower()
                if "vbaproject" in lowered or "externallinks/" in lowered:
                    raise HTTPException(422, "ماکرو یا پیوند خارجی در فایل Excel مجاز نیست")
                if info.file_size > MAX_XLSX_MEMBER_BYTES:
                    raise HTTPException(413, "یکی از اجزای داخلی Excel بیش از حد بزرگ است")
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                    raise HTTPException(413, "حجم بازشده فایل Excel بیش از حد مجاز است")
                ratio = info.file_size / max(info.compress_size, 1)
                if ratio > MAX_XLSX_COMPRESSION_RATIO:
                    raise HTTPException(413, "نسبت فشرده‌سازی فایل Excel بیش از حد مجاز است")
                names.add(normalized_name)
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise HTTPException(422, "ساختار فایل XLSX معتبر نیست")
            if not any(
                name.startswith("xl/worksheets/") and name.endswith(".xml")
                for name in names
            ):
                raise HTTPException(422, "کاربرگ داده در فایل XLSX وجود ندارد")
            bad_member = archive.testzip()
            if bad_member:
                raise HTTPException(422, "کنترل صحت یکی از اجزای فایل Excel ناموفق بود")
    except HTTPException:
        raise
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise HTTPException(422, "فایل XLSX سالم یا قابل‌خواندن نیست") from exc

    workbook = None
    try:
        workbook = load_workbook(
            io.BytesIO(content), read_only=False, data_only=False, keep_links=False
        )
        if len(workbook.worksheets) != 1:
            raise HTTPException(422, "برای جلوگیری از ورود مبهم، فایل Excel باید دقیقاً یک کاربرگ داشته باشد")
        worksheet = workbook.worksheets[0]
        if worksheet.sheet_state != "visible":
            raise HTTPException(422, "کاربرگ فایل Excel باید قابل‌مشاهده باشد")
        if worksheet.max_row is None or worksheet.max_row < 1:
            raise HTTPException(422, "سطر عنوان ستون‌ها در فایل Excel وجود ندارد")
        if worksheet.max_row > MAX_IMPORT_ROWS + 1:
            raise HTTPException(413, f"تعداد ردیف‌های فایل نباید از {MAX_IMPORT_ROWS} بیشتر باشد")
        if worksheet.max_column is None or worksheet.max_column > MAX_XLSX_COLUMNS:
            raise HTTPException(413, f"تعداد ستون‌های فایل Excel نباید از {MAX_XLSX_COLUMNS} بیشتر باشد")
        if worksheet.merged_cells.ranges:
            raise HTTPException(422, "سلول‌های ادغام‌شده در فایل Excel پشتیبانی نمی‌شوند")

        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        canonical_headers: list[str] = []
        numeric_identifier_rows: dict[int, set[str]] = {}
        for row_number, cells in enumerate(
            worksheet.iter_rows(
                min_row=1,
                max_row=worksheet.max_row,
                min_col=1,
                max_col=max(1, worksheet.max_column),
            ),
            start=1,
        ):
            values = [_xlsx_cell_text(cell) for cell in cells]
            if row_number == 1:
                canonical_headers = [
                    _HEADER_ALIASES.get(_header_token(value), "") for value in values
                ]
            else:
                for index, cell in enumerate(cells):
                    field = canonical_headers[index] if index < len(canonical_headers) else ""
                    if field not in {"supplier_code", "national_id", "phone"}:
                        continue
                    value = cell.value
                    number_format = str(getattr(cell, "number_format", "") or "")
                    if (
                        isinstance(value, (int, float))
                        and not isinstance(value, bool)
                        and not re.fullmatch(r"0{2,}", number_format)
                    ):
                        numeric_identifier_rows.setdefault(row_number, set()).add(field)
            writer.writerow(values)

        parsed = _parse_csv(output.getvalue().encode("utf-8"), company_id=company_id)
        for row in parsed:
            numeric_fields = numeric_identifier_rows.get(row["row_number"], set())
            for field in sorted(numeric_fields):
                row["validation_errors"].append(
                    f"سلول {field} باید از نوع Text باشد تا صفرهای ابتدایی شناسه یا شماره تماس حذف نشود"
                )
            row["validation_errors"] = list(dict.fromkeys(row["validation_errors"]))
        return parsed
    except HTTPException:
        raise
    except (InvalidFileException, KeyError, TypeError, ValueError, OSError) as exc:
        raise HTTPException(422, "ساختار داخلی فایل Excel قابل‌پردازش نیست") from exc
    finally:
        if workbook is not None:
            workbook.close()


def _actor_id(actor: dict[str, Any] | None) -> str:
    if actor is None:
        return "anonymous-development"
    return str(actor.get("user_id") or actor.get("email") or "authenticated-user")


def _latest_decisions(db, batch_id: str) -> dict[int, dict[str, Any]]:
    rows = db.execute(
        """
        SELECT d.row_number,d.decision,d.revision,d.actor_id,d.created_at
        FROM import_batch_decisions d
        JOIN (
            SELECT row_number,MAX(revision) AS revision
            FROM import_batch_decisions
            WHERE batch_id=?
            GROUP BY row_number
        ) latest
          ON latest.row_number=d.row_number AND latest.revision=d.revision
        WHERE d.batch_id=?
        """,
        (batch_id, batch_id),
    ).fetchall()
    return {int(row["row_number"]): dict(row) for row in rows}


def _terminal_status(db, batch_id: str) -> str:
    row = db.execute(
        """
        SELECT event_type FROM import_batch_events
        WHERE batch_id=? ORDER BY id DESC LIMIT 1
        """,
        (batch_id,),
    ).fetchone()
    return str(row["event_type"]) if row else "previewed"


def _get_batch_or_404(db, batch_id: str, company_id: str, *, lock: bool = False):
    if lock and is_postgres():
        # SELECT FOR UPDATE requires UPDATE privilege in PostgreSQL, which the
        # append-only import ledger intentionally withholds from holding_app.
        # A transaction-scoped advisory lock serializes this batch without
        # widening table privileges or making its immutable row updatable.
        db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(?, 0))",
            (f"holding.import-batch:{company_id}:{batch_id}",),
        )
    batch = db.execute(
        "SELECT * FROM import_batches WHERE batch_id=? AND company_id=?",
        (batch_id, company_id),
    ).fetchone()
    if batch is None:
        raise HTTPException(404, "بسته واردسازی در شرکت انتخاب‌شده یافت نشد")
    return batch


def _read_rows(db, batch_id: str, company_id: str) -> list[dict[str, Any]]:
    rows = db.execute(
        """
        SELECT * FROM import_batch_rows
        WHERE batch_id=? AND company_id=?
        ORDER BY row_number
        """,
        (batch_id, company_id),
    ).fetchall()
    results: list[dict[str, Any]] = []
    for row in rows:
        number = int(row["row_number"])
        payload = _decrypt_row(
            company_id=company_id,
            batch_id=batch_id,
            row_number=number,
            ciphertext=bytes(row["payload_ciphertext"]),
        )
        results.append(
            {
                "row_number": number,
                "row_sha256": row["row_sha256"],
                "raw": payload.get("raw", {}),
                "values": payload.get("normalized", {}),
                "validation_errors": json.loads(row["validation_errors_json"]),
                "duplicate_kind": row["duplicate_kind"],
                "duplicate_matches": json.loads(row["duplicate_matches_json"]),
                "duplicate_source_row": row["duplicate_source_row"],
            }
        )
    return results


def _summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    invalid = sum(bool(row["validation_errors"]) for row in rows)
    duplicate = sum(
        not row["validation_errors"] and bool(row["duplicate_kind"]) for row in rows
    )
    valid = len(rows) - invalid
    return {
        "total_rows": len(rows),
        "valid_rows": valid,
        "invalid_rows": invalid,
        "duplicate_rows": duplicate,
        "ready_without_decision": valid - duplicate,
    }


def _batch_response(db, batch: dict[str, Any]) -> dict[str, Any]:
    batch_id = str(batch["batch_id"])
    company_id = str(batch["company_id"])
    rows = _read_rows(db, batch_id, company_id)
    summary = _summary(rows)
    decisions = _latest_decisions(db, batch_id)
    for row in rows:
        decision = decisions.get(row["row_number"])
        row["latest_decision"] = (
            {
                key: (
                    _json_timestamp(decision[key])
                    if key == "created_at"
                    else decision[key]
                )
                for key in ("decision", "revision", "actor_id", "created_at")
            }
            if decision
            else None
        )
    results = db.execute(
        """
        SELECT row_number,outcome,entity_id,error_code,created_at
        FROM import_batch_results
        WHERE batch_id=? AND company_id=?
        ORDER BY row_number
        """,
        (batch_id, company_id),
    ).fetchall()
    event = db.execute(
        """
        SELECT event_type,actor_id,details_json,created_at
        FROM import_batch_events
        WHERE batch_id=? AND company_id=?
        ORDER BY id DESC LIMIT 1
        """,
        (batch_id, company_id),
    ).fetchone()
    return {
        "batch_id": batch_id,
        "company_id": company_id,
        "entity_type": batch["entity_type"],
        "source_filename": batch["source_filename"],
        "source_sha256": batch["source_sha256"],
        "source_size_bytes": batch["source_size_bytes"],
        "row_count": batch["row_count"],
        "created_at": _json_timestamp(batch["created_at"]),
        "status": str(event["event_type"]) if event else "previewed",
        "summary": summary,
        "rows": rows,
        "results": [
            {**dict(row), "created_at": _json_timestamp(row["created_at"])}
            for row in results
        ],
        "terminal_event": (
            {
                "event_type": event["event_type"],
                "actor_id": event["actor_id"],
                "details": json.loads(event["details_json"]),
                "created_at": _json_timestamp(event["created_at"]),
            }
            if event
            else None
        ),
    }


@router.post("/supplier-csv", status_code=201)
@router.post("/supplier-xlsx", status_code=201)
async def preview_supplier_file(
    request: Request,
    company_id: str = Query(min_length=1, max_length=80),
    file: UploadFile = File(...),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    filename = _safe_filename(file.filename)
    extension = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    route_extension = (
        "csv" if request.url.path.endswith("/supplier-csv")
        else "xlsx" if request.url.path.endswith("/supplier-xlsx")
        else None
    )
    if extension not in {"csv", "xlsx"} or extension != route_extension:
        raise HTTPException(
            415,
            "نوع فایل باید با مسیر واردسازی انتخاب‌شده مطابقت داشته باشد؛ CSV و XLSX مسیرهای جداگانه دارند و XLS قدیمی پشتیبانی نمی‌شود.",
        )
    content = await file.read(MAX_SOURCE_BYTES + 1)
    await file.close()
    if len(content) > MAX_SOURCE_BYTES:
        raise HTTPException(413, "حجم فایل واردسازی نباید از ۲ مگابایت بیشتر باشد")
    source_sha256 = hashlib.sha256(content).hexdigest()
    parsed = (
        _parse_csv(content, company_id=company_id)
        if extension == "csv"
        else _parse_xlsx(content, company_id=company_id)
    )
    batch_id = uuid.uuid4().hex

    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")

        seen_codes: dict[str, int] = {}
        seen_national_ids: dict[str, int] = {}
        for row in parsed:
            if row["validation_errors"]:
                continue
            values = row["normalized"]
            supplier_code = values["supplier_code"]
            national_id = values["national_id"]

            existing_code = db.execute(
                """
                SELECT id FROM suppliers
                WHERE company_id=? AND supplier_code=?
                ORDER BY id LIMIT 1
                """,
                (company_id, supplier_code),
            ).fetchone()
            prior_code_row = seen_codes.get(supplier_code)
            if existing_code is not None or prior_code_row is not None:
                row["duplicate_kind"] = "supplier_code"
                row["duplicate_matches"] = (
                    [{"source": "existing", "entity_id": int(existing_code["id"])}]
                    if existing_code is not None
                    else [{"source": "batch_row", "row_number": prior_code_row}]
                )
                row["duplicate_source_row"] = prior_code_row
            elif national_id:
                existing_national = db.execute(
                    """
                    SELECT id FROM suppliers
                    WHERE company_id=? AND national_id<>'' AND national_id=?
                    ORDER BY id LIMIT 5
                    """,
                    (company_id, national_id),
                ).fetchall()
                prior_national_row = seen_national_ids.get(national_id)
                if existing_national or prior_national_row is not None:
                    row["duplicate_kind"] = "national_id"
                    row["duplicate_matches"] = (
                        [
                            {"source": "existing", "entity_id": int(match["id"])}
                            for match in existing_national
                        ]
                        if existing_national
                        else [{"source": "batch_row", "row_number": prior_national_row}]
                    )
                    row["duplicate_source_row"] = prior_national_row

            seen_codes.setdefault(supplier_code, row["row_number"])
            if national_id:
                seen_national_ids.setdefault(national_id, row["row_number"])

        db.execute(
            """
            INSERT INTO import_batches(
                batch_id,company_id,entity_type,source_filename,source_sha256,
                source_ciphertext,source_size_bytes,row_count,actor_id
            ) VALUES(?,?,?,?,?,?,?,?,?)
            """,
            (
                batch_id,
                company_id,
                ENTITY_TYPE,
                filename,
                source_sha256,
                _encrypt_source(company_id=company_id, batch_id=batch_id, content=content),
                len(content),
                len(parsed),
                _actor_id(actor),
            ),
        )
        for row in parsed:
            encrypted = _encrypt_row(
                company_id=company_id,
                batch_id=batch_id,
                row_number=row["row_number"],
                payload={"raw": row["raw"], "normalized": row["normalized"]},
            )
            db.execute(
                """
                INSERT INTO import_batch_rows(
                    batch_id,company_id,row_number,row_sha256,payload_ciphertext,
                    validation_errors_json,duplicate_kind,duplicate_matches_json,
                    duplicate_source_row
                ) VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    batch_id,
                    company_id,
                    row["row_number"],
                    row["row_sha256"],
                    encrypted,
                    json.dumps(row["validation_errors"], ensure_ascii=False),
                    row["duplicate_kind"],
                    json.dumps(row["duplicate_matches"], ensure_ascii=False),
                    row["duplicate_source_row"],
                ),
            )

        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="import_batch",
            entity_id=batch_id,
            action="import.batch.previewed",
            details={
                "entity_type": ENTITY_TYPE,
                "source_sha256": source_sha256,
                "source_size_bytes": len(content),
                **_summary(parsed),
            },
        )
        batch = _get_batch_or_404(db, batch_id, company_id)
        return _batch_response(db, dict(batch))


@router.get("/batches/{batch_id}")
def get_import_batch(
    batch_id: str,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        batch = _get_batch_or_404(db, batch_id, company_id)
        return _batch_response(db, dict(batch))


@router.get("/batches/{batch_id}/source")
@router.get("/batches/{batch_id}/source.csv")
@router.get("/batches/{batch_id}/source.xlsx")
def download_import_source(
    batch_id: str,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "specialist")
        batch = _get_batch_or_404(db, batch_id, company_id)
        source = _decrypt_source(
            company_id=company_id,
            batch_id=batch_id,
            ciphertext=bytes(batch["source_ciphertext"]),
        )
        source_filename = str(batch["source_filename"])
        filename = quote(source_filename, safe="")
        media_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if source_filename.lower().endswith(".xlsx")
            else "text/csv; charset=utf-8"
        )
        return Response(
            content=source,
            media_type=media_type,
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )


@router.post("/batches/{batch_id}/decisions")
def record_import_decisions(
    batch_id: str,
    payload: ImportDecisionRequest,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        _get_batch_or_404(db, batch_id, company_id, lock=True)
        status = _terminal_status(db, batch_id)
        if status != "previewed":
            raise HTTPException(409, "بسته واردسازی دیگر قابل تغییر نیست")

        stored_rows = {
            int(row["row_number"]): dict(row)
            for row in db.execute(
                """
                SELECT row_number,validation_errors_json,duplicate_kind
                FROM import_batch_rows WHERE batch_id=? AND company_id=?
                """,
                (batch_id, company_id),
            ).fetchall()
        }
        actor_id = _actor_id(actor)
        decisions_saved = 0
        for item in payload.decisions:
            row = stored_rows.get(item.row_number)
            if row is None:
                raise HTTPException(404, f"ردیف {item.row_number} در بسته یافت نشد")
            errors = json.loads(row["validation_errors_json"])
            duplicate_kind = row["duplicate_kind"]
            if errors or not duplicate_kind:
                raise HTTPException(
                    422, f"برای ردیف {item.row_number} تصمیم تکراری لازم یا مجاز نیست"
                )
            if duplicate_kind == "supplier_code" and item.decision != "skip":
                raise HTTPException(
                    422,
                    f"کد تأمین‌کننده در ردیف {item.row_number} از قبل وجود دارد؛ فقط رد ردیف مجاز است",
                )
            latest = db.execute(
                """
                SELECT MAX(revision) AS revision FROM import_batch_decisions
                WHERE batch_id=? AND row_number=?
                """,
                (batch_id, item.row_number),
            ).fetchone()
            revision = int(latest["revision"] or 0) + 1
            db.execute(
                """
                INSERT INTO import_batch_decisions(
                    batch_id,company_id,row_number,revision,decision,actor_id
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    batch_id,
                    company_id,
                    item.row_number,
                    revision,
                    item.decision,
                    actor_id,
                ),
            )
            decisions_saved += 1

        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="import_batch",
            entity_id=batch_id,
            action="import.batch.decisions_recorded",
            details={"decision_count": decisions_saved},
        )
        return _batch_response(
            db, dict(_get_batch_or_404(db, batch_id, company_id))
        )


def _insert_supplier_row(
    db, *, batch_id: str, company_id: str, row_number: int, actor: dict[str, Any] | None,
    values: dict[str, Any],
) -> tuple[str, str | None]:
    savepoint = f"supplier_import_row_{row_number}"
    db.execute(f"SAVEPOINT {savepoint}")
    try:
        cursor = db.execute(
            """
            INSERT INTO suppliers(
                company_id,supplier_code,name,national_id,contact_name,email,phone
            ) VALUES(?,?,?,?,?,?,?)
            """,
            (
                company_id,
                values["supplier_code"],
                values["name"],
                values.get("national_id", ""),
                values.get("contact_name", ""),
                values.get("email", ""),
                values.get("phone", ""),
            ),
        )
        supplier_id = int(cursor.lastrowid)
        db.execute(f"RELEASE SAVEPOINT {savepoint}")
    except sqlite3.IntegrityError:
        db.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
        db.execute(f"RELEASE SAVEPOINT {savepoint}")
        return "failed", "supplier_code_conflict"

    write_audit(
        db,
        company_id=company_id,
        actor=actor,
        entity_type="supplier",
        entity_id=supplier_id,
        action="supplier.created",
        details={
            "source": "supplier_csv_import",
            "import_batch_id": batch_id,
            "source_row": row_number,
        },
    )
    return "created", str(supplier_id)


@router.post("/batches/{batch_id}/commit")
def commit_import_batch(
    batch_id: str,
    payload: ImportCommitRequest,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        batch = _get_batch_or_404(db, batch_id, company_id, lock=True)
        status = _terminal_status(db, batch_id)
        if status == "committed":
            return JSONResponse(
                status_code=200,
                content=_batch_response(db, dict(batch)),
                headers={"Idempotency-Replayed": "true"},
            )
        if status == "cancelled":
            raise HTTPException(409, "بسته واردسازی لغو شده و قابل ثبت نیست")
        if batch["source_sha256"] != payload.expected_source_sha256:
            raise HTTPException(409, "هش منبع با پیش‌نمایش ثبت‌شده مطابقت ندارد")
        if int(batch["row_count"]) != payload.expected_row_count:
            raise HTTPException(409, "تعداد ردیف‌ها با پیش‌نمایش ثبت‌شده مطابقت ندارد")

        rows = _read_rows(db, batch_id, company_id)
        decisions = _latest_decisions(db, batch_id)
        for row in rows:
            if row["validation_errors"] or not row["duplicate_kind"]:
                continue
            decision = decisions.get(row["row_number"])
            if decision is None:
                raise HTTPException(
                    409,
                    f"برای ردیف تکراری {row['row_number']} باید تصمیم صریح ثبت شود",
                )
            if (
                row["duplicate_kind"] == "supplier_code"
                and decision["decision"] != "skip"
            ):
                raise HTTPException(
                    409, f"ردیف {row['row_number']} با کد تکراری فقط قابل رد است"
                )

        counts = {"created": 0, "skipped": 0, "invalid": 0, "failed": 0}
        for row in rows:
            number = row["row_number"]
            if row["validation_errors"]:
                outcome, entity_id, error_code = "invalid", None, "validation_failed"
            elif row["duplicate_kind"] and decisions[number]["decision"] == "skip":
                outcome, entity_id, error_code = "skipped", None, None
            else:
                outcome, entity_id = _insert_supplier_row(
                    db,
                    batch_id=batch_id,
                    company_id=company_id,
                    row_number=number,
                    actor=actor,
                    values=row["values"],
                )
                error_code = (
                    "supplier_code_conflict" if outcome == "failed" else None
                )

            db.execute(
                """
                INSERT INTO import_batch_results(
                    batch_id,company_id,row_number,outcome,entity_id,error_code
                ) VALUES(?,?,?,?,?,?)
                """,
                (batch_id, company_id, number, outcome, entity_id, error_code),
            )
            counts[outcome] += 1

        details = {"row_count": len(rows), **counts}
        db.execute(
            """
            INSERT INTO import_batch_events(
                batch_id,company_id,event_type,actor_id,details_json
            ) VALUES(?,?,'committed',?,?)
            """,
            (
                batch_id,
                company_id,
                _actor_id(actor),
                json.dumps(details, ensure_ascii=False, sort_keys=True),
            ),
        )
        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="import_batch",
            entity_id=batch_id,
            action="import.batch.committed",
            details=details,
        )
        response = _batch_response(db, dict(batch))
        if counts["failed"]:
            return JSONResponse(status_code=207, content=response)
        return JSONResponse(status_code=201 if counts["created"] else 200, content=response)


@router.post("/batches/{batch_id}/cancel")
def cancel_import_batch(
    batch_id: str,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] | None = Depends(current_actor_optional),
):
    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        _get_batch_or_404(db, batch_id, company_id, lock=True)
        status = _terminal_status(db, batch_id)
        if status == "cancelled":
            return JSONResponse(
                status_code=200,
                content={"batch_id": batch_id, "status": "cancelled", "replayed": True},
                headers={"Idempotency-Replayed": "true"},
            )
        if status == "committed":
            raise HTTPException(409, "بسته ثبت‌شده قابل لغو نیست")
        db.execute(
            """
            INSERT INTO import_batch_events(
                batch_id,company_id,event_type,actor_id,details_json
            ) VALUES(?,?,'cancelled',?,'{}')
            """,
            (batch_id, company_id, _actor_id(actor)),
        )
        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="import_batch",
            entity_id=batch_id,
            action="import.batch.cancelled",
            details={"row_count": int(_get_batch_or_404(db, batch_id, company_id)["row_count"])},
        )
        return {"batch_id": batch_id, "status": "cancelled", "replayed": False}

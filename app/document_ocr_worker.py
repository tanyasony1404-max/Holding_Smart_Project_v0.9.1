"""Bounded, separately invoked OCR worker for immutable contract documents.

The API only creates extraction jobs. This worker is an opt-in process that
claims a tenant-scoped job, re-verifies and decrypts the pinned source document,
runs Tesseract without a shell, and writes only encrypted derived text through
the existing provenance ledger.
"""
from __future__ import annotations

import csv
import io
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from .database import connect
from .documents import EncryptedDocumentStore
from .document_extraction import (
    MAX_EXTRACTED_TEXT_CHARS,
    claim_document_extraction_job,
    complete_document_extraction_job,
    fail_document_extraction_job,
    renew_document_extraction_lease,
)
from .auth import canonical_document_ocr_worker_actor

logger = logging.getLogger("holding_smart.document_ocr")

MAX_SOURCE_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 100
MAX_PAGE_PIXELS = 8_000_000
MAX_RENDERED_PAGE_BYTES = 15 * 1024 * 1024
PDF_RENDER_LONG_EDGE = 2800
DEFAULT_PAGE_TIMEOUT_SECONDS = 45
DEFAULT_COMMAND_TIMEOUT_SECONDS = 15

_MEDIA_TYPES = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
}
_PAGE_SIZE_RE = re.compile(
    r"Page(?:\s+\d+)?\s+size:\s*([0-9.]+)\s+x\s+([0-9.]+)\s+pts",
    re.IGNORECASE,
)
_SINGLE_PAGE_SIZE_RE = re.compile(
    r"^Page size:\s*([0-9.]+)\s+x\s+([0-9.]+)\s+pts",
    re.IGNORECASE | re.MULTILINE,
)
_VERSION_RE = re.compile(r"^tesseract\s+([^\s]+)", re.IGNORECASE)


class WorkerFailure(Exception):
    """Safe, bounded worker error code; never carries extracted or source text."""

    def __init__(self, error_code: str):
        super().__init__(error_code)
        self.error_code = error_code


@dataclass(frozen=True)
class OCRWorkerConfig:
    tesseract_path: str | None = None
    pdfinfo_path: str | None = None
    pdftoppm_path: str | None = None
    page_timeout_seconds: int = DEFAULT_PAGE_TIMEOUT_SECONDS
    command_timeout_seconds: int = DEFAULT_COMMAND_TIMEOUT_SECONDS
    max_pdf_pages: int = MAX_PDF_PAGES

    def __post_init__(self):
        if not 5 <= int(self.page_timeout_seconds) <= 120:
            raise ValueError("page_timeout_seconds must be between 5 and 120")
        if not 3 <= int(self.command_timeout_seconds) <= 30:
            raise ValueError("command_timeout_seconds must be between 3 and 30")
        if not 1 <= int(self.max_pdf_pages) <= MAX_PDF_PAGES:
            raise ValueError("max_pdf_pages is outside the permitted range")


def _resolve_program(explicit: str | None, env_name: str, default_name: str) -> str | None:
    candidate = (explicit or os.getenv(env_name) or "").strip()
    if candidate:
        resolved = shutil.which(candidate)
        if resolved:
            return str(Path(resolved).resolve())
        path = Path(candidate).expanduser()
        if path.is_file():
            return str(path.resolve())
        return None
    resolved = shutil.which(default_name)
    return str(Path(resolved).resolve()) if resolved else None


def _subprocess_environment(temp_dir: Path) -> dict[str, str]:
    # Do not pass database URLs, document keys, or other application secrets to
    # third-party OCR/rendering executables.
    allowed = {
        "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT",
        "LANG", "LC_ALL", "TESSDATA_PREFIX",
    }
    environment = {key: value for key, value in os.environ.items() if key in allowed}
    environment["OMP_THREAD_LIMIT"] = "1"
    environment["OMP_NUM_THREADS"] = "1"
    environment["TEMP"] = str(temp_dir)
    environment["TMP"] = str(temp_dir)
    return environment


def _run_command(
    command: list[str],
    *,
    timeout_seconds: int,
    cwd: Path,
    temp_dir: Path,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            cwd=str(cwd),
            env=_subprocess_environment(temp_dir),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=int(timeout_seconds),
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkerFailure("OCR_TIMEOUT") from exc
    except OSError as exc:
        raise WorkerFailure("ENGINE_UNAVAILABLE") from exc


def _probe_tesseract(
    tesseract: str, languages: str, *, cwd: Path, temp_dir: Path, timeout: int
) -> str:
    version = _run_command(
        [tesseract, "--version"],
        timeout_seconds=timeout,
        cwd=cwd,
        temp_dir=temp_dir,
    )
    if version.returncode != 0:
        raise WorkerFailure("ENGINE_UNAVAILABLE")
    match = _VERSION_RE.search((version.stdout or "").splitlines()[0] if version.stdout else "")
    if not match:
        raise WorkerFailure("ENGINE_UNAVAILABLE")
    engine_version = match.group(1)[:80]

    listed = _run_command(
        [tesseract, "--list-langs"],
        timeout_seconds=timeout,
        cwd=cwd,
        temp_dir=temp_dir,
    )
    if listed.returncode != 0:
        raise WorkerFailure("ENGINE_UNAVAILABLE")
    installed = {
        line.strip()
        for line in (listed.stdout or "").splitlines()
        if re.fullmatch(r"[A-Za-z0-9_]{2,32}", line.strip())
    }
    requested = {part for part in languages.split("+") if part}
    if not requested or not requested.issubset(installed):
        raise WorkerFailure("LANGUAGE_PACK_MISSING")
    return engine_version


def _validate_raster_image(path: Path) -> None:
    if not path.is_file() or path.is_symlink():
        raise WorkerFailure("UNSUPPORTED_FORMAT")
    if path.stat().st_size <= 0 or path.stat().st_size > MAX_RENDERED_PAGE_BYTES:
        raise WorkerFailure("OUTPUT_LIMIT")
    try:
        from PIL import Image
    except ImportError as exc:
        raise WorkerFailure("IMAGE_PROCESSOR_UNAVAILABLE") from exc

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as image_file:
                width, height = image_file.size
                if width < 1 or height < 1 or width * height > MAX_PAGE_PIXELS:
                    raise WorkerFailure("PAGE_GEOMETRY_LIMIT")
                image_file.verify()
    except WorkerFailure:
        raise
    except Exception as exc:
        raise WorkerFailure("UNSUPPORTED_FORMAT") from exc


def _parse_tesseract_tsv(tsv: str) -> tuple[str, float | None]:
    reader = csv.DictReader(io.StringIO(tsv), delimiter="\t")
    lines: dict[tuple[str, str, str], list[str]] = {}
    confidences: list[float] = []
    for row in reader:
        if row.get("level") != "5":
            continue
        word = (row.get("text") or "").strip()
        if not word:
            continue
        key = (row.get("block_num", "0"), row.get("par_num", "0"), row.get("line_num", "0"))
        lines.setdefault(key, []).append(word)
        try:
            confidence = float(row.get("conf", "-1"))
        except (TypeError, ValueError):
            confidence = -1
        if 0 <= confidence <= 100:
            confidences.append(confidence)
    text = "\n".join(" ".join(words) for words in lines.values()).strip()
    average = sum(confidences) / len(confidences) if confidences else None
    return text, average


def _ocr_raster(
    path: Path,
    *,
    tesseract: str,
    languages: str,
    config: OCRWorkerConfig,
    temp_dir: Path,
) -> tuple[str, float | None]:
    _validate_raster_image(path)
    result = _run_command(
        [
            tesseract, str(path), "-", "-l", languages,
            "--oem", "1", "--psm", "3", "tsv",
        ],
        timeout_seconds=config.page_timeout_seconds,
        cwd=temp_dir,
        temp_dir=temp_dir,
    )
    if result.returncode != 0:
        raise WorkerFailure("OCR_FAILED")
    if len(result.stdout.encode("utf-8", errors="replace")) > 4 * 1024 * 1024:
        raise WorkerFailure("OUTPUT_LIMIT")
    text, confidence = _parse_tesseract_tsv(result.stdout)
    if not text:
        raise WorkerFailure("OCR_FAILED")
    return text, confidence


def _pdf_page_geometry(pdfinfo_output: str, page_count: int) -> list[tuple[float, float]]:
    sizes = [
        (float(width), float(height))
        for width, height in _PAGE_SIZE_RE.findall(pdfinfo_output)
    ]
    if not sizes:
        single = _SINGLE_PAGE_SIZE_RE.search(pdfinfo_output)
        if single:
            sizes = [(float(single.group(1)), float(single.group(2)))] * page_count
    if len(sizes) != page_count:
        raise WorkerFailure("PAGE_GEOMETRY_LIMIT")
    for width, height in sizes:
        if not (0 < width <= 20_000 and 0 < height <= 20_000):
            raise WorkerFailure("PAGE_GEOMETRY_LIMIT")
        scale = PDF_RENDER_LONG_EDGE / max(width, height)
        pixels = math.ceil(width * scale) * math.ceil(height * scale)
        if pixels > MAX_PAGE_PIXELS:
            raise WorkerFailure("PAGE_GEOMETRY_LIMIT")
    return sizes


def _extract_pdf(
    source_path: Path,
    *,
    tesseract: str,
    pdfinfo: str,
    pdftoppm: str,
    languages: str,
    config: OCRWorkerConfig,
    temp_dir: Path,
    renew_lease,
) -> tuple[str, int, float | None, str]:
    info = _run_command(
        [pdfinfo, "-f", "1", "-l", str(config.max_pdf_pages + 1), str(source_path)],
        timeout_seconds=config.command_timeout_seconds,
        cwd=temp_dir,
        temp_dir=temp_dir,
    )
    if info.returncode != 0:
        raise WorkerFailure("UNSUPPORTED_FORMAT")
    match = re.search(r"^Pages:\s*(\d+)\s*$", info.stdout or "", re.MULTILINE)
    if not match:
        raise WorkerFailure("UNSUPPORTED_FORMAT")
    if re.search(r"^Encrypted:\s+yes\b", info.stdout or "", re.IGNORECASE | re.MULTILINE):
        raise WorkerFailure("UNSUPPORTED_FORMAT")
    page_count = int(match.group(1))
    if page_count < 1 or page_count > config.max_pdf_pages:
        raise WorkerFailure("PAGE_LIMIT_EXCEEDED")
    _pdf_page_geometry(info.stdout, page_count)

    page_texts: list[str] = []
    confidence_values: list[float] = []
    for page_number in range(1, page_count + 1):
        if not renew_lease():
            raise WorkerFailure("WORKER_INTERRUPTED")
        prefix = temp_dir / f"rendered-page-{page_number:04d}"
        render = _run_command(
            [
                pdftoppm, "-f", str(page_number), "-l", str(page_number),
                "-scale-to", str(PDF_RENDER_LONG_EDGE), "-singlefile", "-png",
                str(source_path), str(prefix),
            ],
            timeout_seconds=config.page_timeout_seconds,
            cwd=temp_dir,
            temp_dir=temp_dir,
        )
        if render.returncode != 0:
            raise WorkerFailure("RENDER_FAILED")
        rendered = Path(str(prefix) + ".png")
        text, confidence = _ocr_raster(
            rendered,
            tesseract=tesseract,
            languages=languages,
            config=config,
            temp_dir=temp_dir,
        )
        page_texts.append(text)
        if confidence is not None:
            confidence_values.append(confidence)
        try:
            rendered.unlink()
        except FileNotFoundError:
            pass
        combined = "\n\n".join(page_texts)
        if len(combined) > MAX_EXTRACTED_TEXT_CHARS:
            raise WorkerFailure("OUTPUT_LIMIT")
    average = sum(confidence_values) / len(confidence_values) if confidence_values else None
    return "\n\n".join(page_texts), page_count, average, "pdf"


def _load_source_document(
    *, company_id: str, job: dict[str, Any], actor: dict[str, Any] | None
) -> tuple[dict[str, Any], bytes]:
    with connect() as db:
        actor = canonical_document_ocr_worker_actor(db, actor, company_id)
        row = db.execute(
            """SELECT id,company_id,contract_id,version_number,object_key,
                      original_filename,media_type,size_bytes,sha256
               FROM contract_documents
               WHERE id=? AND company_id=? AND contract_id=? AND version_number=?""",
            (
                job["document_id"], company_id, job["contract_id"],
                job["version_number"],
            ),
        ).fetchone()
        if row is None:
            raise WorkerFailure("SOURCE_HASH_MISMATCH")
        document = dict(row)
    if document["sha256"] != job["source_sha256"]:
        raise WorkerFailure("SOURCE_HASH_MISMATCH")
    if not 1 <= int(document["size_bytes"]) <= MAX_SOURCE_BYTES:
        raise WorkerFailure("OUTPUT_LIMIT")
    data = EncryptedDocumentStore().read(
        object_key=document["object_key"],
        company_id=company_id,
        contract_id=int(document["contract_id"]),
        version_number=int(document["version_number"]),
        document_id=str(document["id"]),
    )
    import hashlib

    if len(data) != int(document["size_bytes"]):
        raise WorkerFailure("SOURCE_HASH_MISMATCH")
    if hashlib.sha256(data).hexdigest() != job["source_sha256"]:
        raise WorkerFailure("SOURCE_HASH_MISMATCH")
    return document, data


def _write_private_source(temp_dir: Path, document: dict[str, Any], data: bytes) -> Path:
    suffix = _MEDIA_TYPES.get(str(document["media_type"]))
    if suffix is None:
        raise WorkerFailure("UNSUPPORTED_FORMAT")
    path = temp_dir / ("source" + suffix)
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    if os.name != "nt":
        os.chmod(path, 0o600)
    if suffix == ".pdf" and not data.startswith(b"%PDF-"):
        raise WorkerFailure("UNSUPPORTED_FORMAT")
    if suffix == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise WorkerFailure("UNSUPPORTED_FORMAT")
    if suffix == ".jpg" and not data.startswith(b"\xff\xd8\xff"):
        raise WorkerFailure("UNSUPPORTED_FORMAT")
    return path


def _authorization_result(exc: HTTPException, *, job_id: str | None = None) -> dict[str, Any] | None:
    """Translate authentication failures into terminal worker states.

    A revoked/expired session (401) is different from a valid identity that is
    not assigned the exclusive OCR service role (403). Neither condition may
    be recorded as an OCR processing failure because the worker is no longer
    authorized to write to the ledger.
    """
    if exc.status_code == 401:
        status = "auth_lost"
    elif exc.status_code == 403:
        status = "access_denied"
    else:
        return None
    result: dict[str, Any] = {"status": status}
    if job_id is not None:
        result["job_id"] = job_id
    return result


def _lease_lost_result(*, job_id: str) -> dict[str, Any]:
    return {"status": "stale", "job_id": job_id}


def run_one_document_extraction_job(
    *,
    company_id: str,
    worker_id: str,
    actor: dict[str, Any] | None = None,
    config: OCRWorkerConfig | None = None,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Claim, OCR and complete one job. The API process never calls this function."""
    config = config or OCRWorkerConfig()
    try:
        if actor is not None:
            with connect() as db:
                actor = canonical_document_ocr_worker_actor(db, actor, company_id)
        job = claim_document_extraction_job(
            company_id=company_id,
            worker_id=worker_id,
            lease_seconds=15 * 60,
            job_id=job_id,
            actor=actor,
        )
    except HTTPException as exc:
        auth_result = _authorization_result(exc)
        if auth_result is not None:
            logger.warning("document OCR worker authorization stopped before claim: status=%s", auth_result["status"])
            return auth_result
        raise
    if job is None:
        return {"status": "idle"}

    claimed_job_id = str(job["id"])

    def _renew() -> bool:
        return renew_document_extraction_lease(
            company_id=company_id,
            job_id=claimed_job_id,
            worker_id=worker_id,
            actor=actor,
            lease_seconds=15 * 60,
        )

    try:
        document, source_bytes = _load_source_document(
            company_id=company_id, job=job, actor=actor
        )
        tesseract = _resolve_program(
            config.tesseract_path, "HOLDING_SMART_TESSERACT_PATH", "tesseract"
        )
        if not tesseract:
            raise WorkerFailure("ENGINE_UNAVAILABLE")
        poppler_info = None
        poppler_render = None
        if document["media_type"] == "application/pdf":
            poppler_info = _resolve_program(
                config.pdfinfo_path, "HOLDING_SMART_PDFINFO_PATH", "pdfinfo"
            )
            poppler_render = _resolve_program(
                config.pdftoppm_path, "HOLDING_SMART_PDFTOPPM_PATH", "pdftoppm"
            )
            if not poppler_info or not poppler_render:
                raise WorkerFailure("PDF_RENDERER_UNAVAILABLE")

        with tempfile.TemporaryDirectory(prefix="holding-smart-ocr-") as temp_name:
            temp_dir = Path(temp_name).resolve()
            engine_version = _probe_tesseract(
                tesseract,
                str(job["languages"]),
                cwd=temp_dir,
                temp_dir=temp_dir,
                timeout=config.command_timeout_seconds,
            )
            if not _renew():
                raise WorkerFailure("WORKER_INTERRUPTED")
            source_path = _write_private_source(temp_dir, document, source_bytes)

            if document["media_type"] == "application/pdf":
                extracted_text, pages, confidence, _ = _extract_pdf(
                    source_path,
                    tesseract=tesseract,
                    pdfinfo=str(poppler_info),
                    pdftoppm=str(poppler_render),
                    languages=str(job["languages"]),
                    config=config,
                    temp_dir=temp_dir,
                    renew_lease=_renew,
                )
            else:
                extracted_text, confidence = _ocr_raster(
                    source_path,
                    tesseract=tesseract,
                    languages=str(job["languages"]),
                    config=config,
                    temp_dir=temp_dir,
                )
                pages = 1

        if not _renew():
            raise WorkerFailure("WORKER_INTERRUPTED")
        complete_document_extraction_job(
            company_id=company_id,
            job_id=claimed_job_id,
            worker_id=worker_id,
            engine_version=engine_version,
            extracted_text=extracted_text,
            pages_processed=pages,
            average_confidence=confidence,
            actor=actor,
        )
        logger.info(
            "document extraction completed: job_id=%s company_id=%s pages=%d",
            claimed_job_id,
            company_id,
            pages,
        )
        return {"status": "completed", "job_id": claimed_job_id, "pages_processed": pages}
    except WorkerFailure as failure:
        try:
            fail_document_extraction_job(
                company_id=company_id,
                job_id=claimed_job_id,
                worker_id=worker_id,
                error_code=failure.error_code,
                actor=actor,
            )
        except HTTPException as exc:
            auth_result = _authorization_result(exc, job_id=claimed_job_id)
            if auth_result is not None:
                logger.warning("document extraction authorization lost while recording failure: job_id=%s status=%s", claimed_job_id, auth_result["status"])
                return auth_result
            logger.warning("document extraction lease lost: job_id=%s", claimed_job_id)
            return _lease_lost_result(job_id=claimed_job_id)
        logger.warning(
            "document extraction failed: job_id=%s code=%s",
            claimed_job_id,
            failure.error_code,
        )
        return {
            "status": "failed",
            "job_id": claimed_job_id,
            "error_code": failure.error_code,
        }
    except HTTPException as exc:
        auth_result = _authorization_result(exc, job_id=claimed_job_id)
        if auth_result is not None:
            logger.warning("document extraction authorization stopped processing: job_id=%s status=%s", claimed_job_id, auth_result["status"])
            return auth_result
        if exc.status_code == 409:
            logger.warning("document extraction lease lost: job_id=%s", claimed_job_id)
            return _lease_lost_result(job_id=claimed_job_id)
        try:
            fail_document_extraction_job(
                company_id=company_id,
                job_id=claimed_job_id,
                worker_id=worker_id,
                error_code="OCR_FAILED",
                actor=actor,
            )
        except HTTPException as fail_exc:
            auth_result = _authorization_result(fail_exc, job_id=claimed_job_id)
            if auth_result is not None:
                return auth_result
            return _lease_lost_result(job_id=claimed_job_id)
        return {"status": "failed", "job_id": claimed_job_id, "error_code": "OCR_FAILED"}
    except Exception:
        logger.exception("unexpected document OCR worker error: job_id=%s", claimed_job_id)
        try:
            fail_document_extraction_job(
                company_id=company_id,
                job_id=claimed_job_id,
                worker_id=worker_id,
                error_code="OCR_FAILED",
                actor=actor,
            )
        except HTTPException as fail_exc:
            auth_result = _authorization_result(fail_exc, job_id=claimed_job_id)
            if auth_result is not None:
                return auth_result
            return _lease_lost_result(job_id=claimed_job_id)
        return {"status": "failed", "job_id": claimed_job_id, "error_code": "OCR_FAILED"}

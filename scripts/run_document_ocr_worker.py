"""Run one tenant-scoped document OCR job or poll continuously.

This is a separate worker process, not part of the FastAPI request lifecycle.
The worker identity must have only the document_ocr_worker role in the selected company.
"""
from __future__ import annotations

import argparse
import logging
import os
import platform
import re
import stat
import time
from pathlib import Path

from app.auth import authenticate_token, auth_required
from app.document_ocr_worker import OCRWorkerConfig, run_one_document_extraction_job


MAX_SESSION_TOKEN_BYTES = 4096
WORKER_EXIT_CODES = {"auth_lost": 3, "stale": 4, "access_denied": 5}


def _read_session_token() -> str:
    """Read exactly one bearer token from the environment or a protected file."""
    direct = os.getenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN")
    token_file = os.getenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE")
    if direct and token_file:
        raise SystemExit("Configure either SESSION_TOKEN or SESSION_TOKEN_FILE, not both.")
    if token_file:
        path = Path(token_file)
        if not path.is_absolute():
            raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE must be an absolute path.")
        # O_NOFOLLOW is unavailable on some Windows hosts. Always inspect
        # the directory entry and compare its identity to the opened handle.
        try:
            path_info = os.lstat(path)
        except OSError as exc:
            raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE could not be inspected safely.") from exc
        if stat.S_ISLNK(path_info.st_mode):
            raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE must not be a symbolic link.")
        if not stat.S_ISREG(path_info.st_mode):
            raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE must be a regular file.")
        flags = (
            os.O_RDONLY
            | getattr(os, "O_CLOEXEC", 0)
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        try:
            descriptor = os.open(str(path), flags)
        except OSError as exc:
            raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE could not be opened safely.") from exc
        try:
            info = os.fstat(descriptor)
            if (info.st_dev, info.st_ino) != (path_info.st_dev, path_info.st_ino):
                raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE changed during open.")
            if not stat.S_ISREG(info.st_mode) or info.st_size < 1 or info.st_size > MAX_SESSION_TOKEN_BYTES:
                raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE must be a regular file of 1..4096 bytes.")
            if os.name != "nt":
                if info.st_uid != os.geteuid():
                    raise SystemExit(
                        "HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE must be owned by the worker user."
                    )
                if stat.S_IMODE(info.st_mode) != 0o400:
                    raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE must have mode 0400.")
            chunks = bytearray()
            while len(chunks) <= MAX_SESSION_TOKEN_BYTES:
                block = os.read(descriptor, min(1024, MAX_SESSION_TOKEN_BYTES + 1 - len(chunks)))
                if not block:
                    break
                chunks.extend(block)
            if len(chunks) > MAX_SESSION_TOKEN_BYTES:
                raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE exceeds 4096 bytes.")
            try:
                token = bytes(chunks).decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE must contain UTF-8.") from exc
        finally:
            os.close(descriptor)
    else:
        token = direct or ""
    if token and (len(token.encode("utf-8")) > MAX_SESSION_TOKEN_BYTES or any(ch.isspace() for ch in token)):
        raise SystemExit("The OCR worker session token must be at most 4096 characters and contain no whitespace.")
    return token


def _worker_context():
    company_id = os.getenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "").strip()
    if not company_id or len(company_id) > 80:
        raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID must be configured.")
    worker_id = os.getenv(
        "HOLDING_SMART_DOCUMENT_WORKER_ID",
        f"{platform.node()}-{os.getpid()}",
    )[:80]
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", worker_id):
        raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_ID contains unsupported characters.")

    # Authenticate with a revocable bearer session, not a configured user ID.
    # The DB session is revalidated by every individual worker operation.
    session_token = _read_session_token()
    actor = authenticate_token(session_token) if session_token else None
    if session_token and actor is None:
        raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN is invalid, expired or revoked.")
    if auth_required() and actor is None:
        raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN is required when authentication is enabled.")
    return company_id, worker_id, actor


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Process the tenant-scoped encrypted contract document OCR queue."
    )
    parser.add_argument("--once", action="store_true", help="claim at most one job and exit")
    parser.add_argument("--poll-seconds", type=int, default=5)
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR"), default="INFO")
    args = parser.parse_args()
    if not 1 <= args.poll_seconds <= 60:
        parser.error("--poll-seconds must be between 1 and 60")

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    try:
        company_id, worker_id, actor = _worker_context()
    except SystemExit as exc:
        message = str(exc).lower()
        if "session_token" in message and any(term in message for term in ("invalid", "expired", "revoked", "required")):
            logging.getLogger(__name__).error("document OCR worker session authentication failed")
            return WORKER_EXIT_CODES["auth_lost"]
        raise
    config = OCRWorkerConfig()
    logging.getLogger(__name__).info(
        "document OCR worker started: worker_id=%s company_id=%s once=%s",
        worker_id,
        company_id,
        args.once,
    )
    while True:
        result = run_one_document_extraction_job(
            company_id=company_id,
            worker_id=worker_id,
            actor=actor,
            config=config,
        )
        status = result.get("status")
        logging.getLogger(__name__).info(
            "document OCR worker result: status=%s job_id=%s error_code=%s",
            status,
            result.get("job_id", ""),
            result.get("error_code", ""),
        )
        if status in {"auth_lost", "access_denied"}:
            return WORKER_EXIT_CODES[status]
        if status == "stale":
            if args.once:
                return WORKER_EXIT_CODES[status]
            # A stale lease is not an authorization failure. Keep the
            # supervised worker alive and retry after the configured backoff.
            time.sleep(args.poll_seconds)
            continue
        if status not in {"completed", "idle", "failed"}:
            logging.getLogger(__name__).error(
                "document OCR worker returned an unexpected status: %r", status
            )
            return 2
        if args.once:
            # A one-shot invocation is commonly supervised by a scheduler.
            # Do not report a failed job as a successful process exit.
            return 1 if status == "failed" else 0
        if status in {"idle", "failed"}:
            # Idle queues and recorded failures must not create a CPU/log hot loop.
            time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())

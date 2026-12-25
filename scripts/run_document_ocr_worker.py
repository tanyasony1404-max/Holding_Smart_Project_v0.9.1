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
import time

from app.auth import auth_required
from app.document_ocr_worker import OCRWorkerConfig, run_one_document_extraction_job


def _worker_context():
    company_id = os.getenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "").strip()
    if not company_id or len(company_id) > 80:
        raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID must be configured.")
    worker_id = os.getenv(
        "HOLDING_SMART_DOCUMENT_WORKER_ID",
        f"{platform.node()}-{os.getpid()}",
    )[:80]
    raw_user_id = os.getenv("HOLDING_SMART_DOCUMENT_WORKER_USER_ID", "").strip()
    actor = None
    if raw_user_id:
        try:
            user_id = int(raw_user_id)
        except ValueError as exc:
            raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_USER_ID must be an integer.") from exc
        if user_id <= 0:
            raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_USER_ID must be positive.")
        # Do not accept an environment-provided email for audit attribution.
        # The active canonical identity is resolved from the database after
        # the signed user/company context is established.
        actor = {"user_id": user_id}
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", worker_id):
        raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_ID contains unsupported characters.")
    if auth_required() and actor is None:
        raise SystemExit("HOLDING_SMART_DOCUMENT_WORKER_USER_ID is required when authentication is enabled.")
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
    company_id, worker_id, actor = _worker_context()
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
            # Failed jobs are durably marked by the worker. Back off before
            # polling again so a persistent engine/configuration failure does
            # not create a CPU/log hot loop.
            time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())

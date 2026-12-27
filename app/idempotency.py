"""Transactional idempotency primitives shared by contract and commercial writes."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from typing import Any

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel


@dataclass(frozen=True)
class IdempotencyReplay:
    status_code: int
    body: Any


_IDEMPOTENCY_KEY_PATTERN = re.compile(r"^[A-Za-z0-9._~:-]{16,128}$")


def _claim_idempotency(
    db,
    *,
    company_id: str,
    actor: dict | None,
    operation: str,
    key: str | None,
    payload: BaseModel,
) -> IdempotencyReplay | None:
    """Reserve a key inside the business transaction, or return its committed response.

    The reservation and business write share one database transaction. A competing
    request blocks on the unique key until the first transaction commits or rolls
    back, so a visible row always contains a completed response.
    """
    if key is None:
        return None
    if not _IDEMPOTENCY_KEY_PATTERN.fullmatch(key):
        raise HTTPException(
            422,
            "کلید Idempotency باید ۱۶ تا ۱۲۸ نویسهٔ انگلیسی مجاز و بدون فاصله داشته باشد",
        )

    actor_id = int(actor["user_id"]) if actor is not None else 0
    payload_json = json.dumps(
        jsonable_encoder(payload.model_dump(mode="json")),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    request_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()

    # Keys are guaranteed for seven days. Reusing an expired key starts a new
    # operation; callers must generate a new key for each intentional action.
    now_utc = datetime.now(timezone.utc).isoformat()
    expires_at = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    db.execute(
        """DELETE FROM api_idempotency_records
           WHERE company_id=? AND expires_at <= ?""",
        (company_id, now_utc),
    )
    inserted = db.execute(
        """INSERT INTO api_idempotency_records(
               company_id,actor_id,operation,idempotency_key,request_hash,expires_at
           ) VALUES(?,?,?,?,?,?)
           ON CONFLICT(company_id,actor_id,operation,idempotency_key) DO NOTHING""",
        (company_id, actor_id, operation, key, request_hash, expires_at),
    )
    if inserted.rowcount == 1:
        return None

    existing = db.execute(
        """SELECT request_hash,response_status,response_body
           FROM api_idempotency_records
           WHERE company_id=? AND actor_id=? AND operation=? AND idempotency_key=?""",
        (company_id, actor_id, operation, key),
    ).fetchone()
    if existing is None:
        raise HTTPException(
            503,
            "وضعیت درخواست تکراری قابل بازیابی نیست؛ پیش از ارسال مجدد موجودی عملیات را بررسی کنید",
        )
    if existing["request_hash"] != request_hash:
        raise HTTPException(409, "این کلید Idempotency قبلاً برای محتوای متفاوتی استفاده شده است")
    if existing["response_status"] is None or existing["response_body"] is None:
        raise HTTPException(409, "درخواست دارای این کلید هنوز پاسخ نهایی ندارد؛ وضعیت عملیات را بررسی کنید")
    return IdempotencyReplay(
        status_code=int(existing["response_status"]),
        body=json.loads(existing["response_body"]),
    )


def _complete_idempotency(
    db,
    *,
    company_id: str,
    actor: dict | None,
    operation: str,
    key: str | None,
    status_code: int,
    body: Any,
) -> None:
    if key is None:
        return
    actor_id = int(actor["user_id"]) if actor is not None else 0
    response_json = json.dumps(
        jsonable_encoder(body),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    updated = db.execute(
        """UPDATE api_idempotency_records
           SET response_status=?,response_body=?
           WHERE company_id=? AND actor_id=? AND operation=? AND idempotency_key=?
             AND response_status IS NULL""",
        (status_code, response_json, company_id, actor_id, operation, key),
    )
    if updated.rowcount != 1:
        raise RuntimeError("Idempotency response could not be committed with the business operation")

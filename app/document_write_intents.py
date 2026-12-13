"""Durable lifecycle primitives for encrypted contract document writes.

This module deliberately contains only database state operations. The document
HTTP handlers are wired to these primitives in the next implementation slice;
until then the ledger is schema- and test-covered but not a recovery worker.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from .database import is_postgres

INTENT_STATES = frozenset({
    "PREPARED",
    "OBJECT_WRITTEN",
    "COMMITTED",
    "CLEANUP_PENDING",
    "QUARANTINED",
    "FAILED",
})

ALLOWED_TRANSITIONS = {
    "PREPARED": frozenset({"OBJECT_WRITTEN", "CLEANUP_PENDING", "QUARANTINED", "FAILED"}),
    "OBJECT_WRITTEN": frozenset({"COMMITTED", "CLEANUP_PENDING", "QUARANTINED", "FAILED"}),
    "CLEANUP_PENDING": frozenset({"FAILED", "QUARANTINED"}),
    "COMMITTED": frozenset(),
    "QUARANTINED": frozenset(),
    "FAILED": frozenset(),
}

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_OBJECT_KEY_RE = re.compile(r"^[a-f0-9]{2}/[a-f0-9]{32}\.enc$")


class DocumentWriteIntentError(RuntimeError):
    """Base error for a document write intent operation."""


class DocumentWriteIntentNotFound(DocumentWriteIntentError):
    """The intent is not visible in the specified tenant."""


class InvalidDocumentWriteIntentTransition(DocumentWriteIntentError):
    """A requested state transition is not permitted."""


class IdempotencyFingerprintMismatch(DocumentWriteIntentError):
    """An idempotency key was reused with a different logical payload."""


def document_request_fingerprint(
    *,
    company_id: str,
    contract_id: int,
    version_number: int,
    operation_kind: str,
    plaintext_sha256: str,
    size_bytes: int,
    media_type: str,
    original_filename: str,
    created_by: str,
) -> str:
    """Return a stable fingerprint over the logical write, not encrypted bytes."""
    if not _SHA256_RE.fullmatch(plaintext_sha256):
        raise ValueError("plaintext_sha256 must be a lowercase SHA-256 digest")
    if operation_kind not in {"upload", "generate_docx", "generate_pdf"}:
        raise ValueError("Unsupported document write operation")
    canonical = {
        "company_id": company_id,
        "contract_id": int(contract_id),
        "version_number": int(version_number),
        "operation_kind": operation_kind,
        "plaintext_sha256": plaintext_sha256,
        "size_bytes": int(size_bytes),
        "media_type": media_type,
        "original_filename": original_filename,
        "created_by": created_by,
    }
    encoded = json.dumps(
        canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()



def document_generation_request_fingerprint(
    *,
    company_id: str,
    contract_id: int,
    version_number: int,
    operation_kind: str,
    template_id: int,
    template_version: int,
    contract: dict[str, Any],
    template: dict[str, Any],
    body_snapshot: str,
) -> str:
    """Fingerprint immutable inputs before rendering a generated document."""
    if operation_kind not in {"generate_docx", "generate_pdf"}:
        raise ValueError("Unsupported document generation operation")
    contract_fields = (
        "company_id", "contract_number", "title", "contract_type",
        "counterparty_name", "counterparty_registration_no",
        "responsible_person", "amount_minor", "currency",
        "start_date", "end_date", "notes", "created_at",
    )
    template_fields = ("code", "name_snapshot", "category_snapshot", "version_number")
    canonical = {
        "company_id": company_id,
        "contract_id": int(contract_id),
        "version_number": int(version_number),
        "operation_kind": operation_kind,
        "template_id": int(template_id),
        "template_version": int(template_version),
        "contract": {key: contract.get(key) for key in contract_fields},
        "template": {key: template.get(key) for key in template_fields},
        "body_snapshot": body_snapshot,
    }
    encoded = json.dumps(
        canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _normalize_rendered_at(value: Any) -> str:
    """Normalize a timestamp to second-precision UTC ISO-8601."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("rendered_at must be an aware datetime or ISO-8601 string")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def reserve_document_generation_request(
    db,
    *,
    company_id: str,
    contract_id: int,
    version_number: int,
    operation_kind: str,
    idempotency_key: str,
    request_fingerprint: str,
    created_by: str,
) -> str:
    """Reserve one stable render timestamp for a logical generation request.

    The caller owns a company-authorized transaction. Concurrent requests with
    the same key converge on the first timestamp; changed inputs fail closed.
    """
    if operation_kind not in {"generate_docx", "generate_pdf"}:
        raise ValueError("Unsupported document generation operation")
    if not re.fullmatch(r"[A-Za-z0-9._~:-]{16,128}", idempotency_key):
        raise ValueError("idempotency_key must contain 16-128 allowed ASCII characters")
    if not _SHA256_RE.fullmatch(request_fingerprint):
        raise ValueError("request_fingerprint must be a lowercase SHA-256 digest")

    rendered_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    db.execute(
        """INSERT INTO document_generation_requests(
               id,company_id,contract_id,version_number,operation_kind,
               idempotency_key,request_fingerprint,rendered_at,created_by
           ) VALUES(?,?,?,?,?,?,?,?,?)
           ON CONFLICT(company_id,created_by,operation_kind,idempotency_key)
           DO NOTHING""",
        (
            uuid.uuid4().hex, company_id, int(contract_id), int(version_number),
            operation_kind, idempotency_key, request_fingerprint, rendered_at, created_by,
        ),
    )
    row = db.execute(
        """SELECT contract_id,version_number,request_fingerprint,rendered_at
           FROM document_generation_requests
           WHERE company_id=? AND created_by=? AND operation_kind=?
             AND idempotency_key=?""",
        (company_id, created_by, operation_kind, idempotency_key),
    ).fetchone()
    if row is None:
        raise DocumentWriteIntentNotFound(
            "The stable document generation request could not be loaded after reservation"
        )
    if (
        int(row["contract_id"]) != int(contract_id)
        or int(row["version_number"]) != int(version_number)
        or row["request_fingerprint"] != request_fingerprint
    ):
        raise IdempotencyFingerprintMismatch(
            "The document generation idempotency key was reused with different source inputs"
        )
    return _normalize_rendered_at(row["rendered_at"])


def get_document_write_intent(
    db, *, intent_id: str, company_id: str, for_update: bool = False
):
    """Read an intent only through the specified tenant scope."""
    row = db.execute(
        """SELECT id,company_id,contract_id,version_number,document_id,object_key,
                  operation_kind,idempotency_key,request_fingerprint,plaintext_sha256,
                  ciphertext_sha256,size_bytes,media_type,original_filename,created_by,
                  state,lease_owner,lease_expires_at,attempt_count,next_attempt_at,
                  last_error_code,created_at,updated_at,committed_at
           FROM document_write_intents
           WHERE id=? AND company_id=?"""
        + (" FOR UPDATE" if for_update and is_postgres() else ""),
        (intent_id, company_id),
    ).fetchone()
    return dict(row) if row is not None else None


def create_or_get_document_write_intent(
    db,
    *,
    company_id: str,
    contract_id: int,
    version_number: int,
    document_id: str,
    object_key: str,
    operation_kind: str,
    idempotency_key: str | None,
    request_fingerprint: str,
    plaintext_sha256: str,
    size_bytes: int,
    media_type: str,
    original_filename: str,
    created_by: str,
    intent_id: str | None = None,
) -> dict[str, Any]:
    """Create PREPARED state, or return an identical prior intent for the same key.

    The caller owns the transaction and must commit the row before writing the
    encrypted object. A conflicting key/payload is never silently reused.
    """
    if not _SHA256_RE.fullmatch(request_fingerprint):
        raise ValueError("request_fingerprint must be a lowercase SHA-256 digest")
    if not _SHA256_RE.fullmatch(plaintext_sha256):
        raise ValueError("plaintext_sha256 must be a lowercase SHA-256 digest")
    if not _OBJECT_KEY_RE.fullmatch(object_key):
        raise ValueError("object_key is not a server-generated document key")
    if operation_kind not in {"upload", "generate_docx", "generate_pdf"}:
        raise ValueError("Unsupported document write operation")
    if idempotency_key is not None and not re.fullmatch(
        r"[A-Za-z0-9._~:-]{16,128}", idempotency_key
    ):
        raise ValueError("idempotency_key must contain 16-128 allowed ASCII characters")
    if int(size_bytes) <= 0 or int(size_bytes) > 10 * 1024 * 1024:
        raise ValueError("Document size is outside the configured limit")

    intent_id = intent_id or uuid.uuid4().hex
    inserted = db.execute(
        """INSERT INTO document_write_intents(
               id,company_id,contract_id,version_number,document_id,object_key,
               operation_kind,idempotency_key,request_fingerprint,plaintext_sha256,
               size_bytes,media_type,original_filename,created_by,state
           ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'PREPARED')
           ON CONFLICT(company_id,created_by,operation_kind,idempotency_key)
           DO NOTHING""",
        (
            intent_id, company_id, int(contract_id), int(version_number),
            document_id, object_key, operation_kind, idempotency_key,
            request_fingerprint, plaintext_sha256, int(size_bytes),
            media_type, original_filename, created_by,
        ),
    )
    if inserted.rowcount == 1:
        row = get_document_write_intent(
            db, intent_id=intent_id, company_id=company_id
        )
        if row is None:
            raise DocumentWriteIntentNotFound("New document intent could not be read")
        return row

    # INSERT ... ON CONFLICT serializes concurrent retries on the unique key.
    # A caller with no idempotency key cannot reach this conflict target for an
    # identical request; any remaining conflict is an actual identity collision.
    if idempotency_key is None:
        raise DocumentWriteIntentError("A document write intent identity already exists")

    existing = db.execute(
        """SELECT id,request_fingerprint FROM document_write_intents
           WHERE company_id=? AND created_by=? AND operation_kind=?
             AND idempotency_key=?""",
        (company_id, created_by, operation_kind, idempotency_key),
    ).fetchone()
    if existing is None:
        raise DocumentWriteIntentNotFound(
            "The idempotent document write intent could not be loaded after conflict"
        )
    if existing["request_fingerprint"] != request_fingerprint:
        raise IdempotencyFingerprintMismatch(
            "The document idempotency key was used with a different payload"
        )
    row = get_document_write_intent(
        db, intent_id=existing["id"], company_id=company_id
    )
    if row is None:
        raise DocumentWriteIntentNotFound("Existing document intent is not visible")
    return row


def claim_document_write_intent(
    db,
    *,
    intent_id: str,
    company_id: str,
    lease_owner: str,
    lease_seconds: int = 120,
) -> dict[str, Any]:
    """Claim or renew a short lease for PREPARED/OBJECT_WRITTEN recovery work.

    The caller must commit the transaction before performing filesystem I/O.
    PostgreSQL serializes claimants with row locking; SQLite callers should
    start the transaction with BEGIN IMMEDIATE before invoking this function.
    """
    if not re.fullmatch(r"[A-Za-z0-9._:-]{16,128}", lease_owner):
        raise ValueError("lease_owner must be a non-empty opaque ASCII identifier")
    if not 5 <= int(lease_seconds) <= 900:
        raise ValueError("lease_seconds must be between 5 and 900")

    statement = """SELECT id,company_id,state,lease_owner,lease_expires_at,
                          attempt_count
                   FROM document_write_intents
                   WHERE id=? AND company_id=?"""
    if is_postgres():
        statement += " FOR UPDATE"
    row = db.execute(statement, (intent_id, company_id)).fetchone()
    if row is None:
        raise DocumentWriteIntentNotFound("Document write intent was not found")
    if row["state"] not in {"PREPARED", "OBJECT_WRITTEN"}:
        raise InvalidDocumentWriteIntentTransition(
            f"Intent in {row['state']} state cannot be claimed"
        )

    now = datetime.now(timezone.utc)
    current_owner = row["lease_owner"]
    expires_at = row["lease_expires_at"]
    if expires_at is not None:
        if isinstance(expires_at, str):
            expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at > now and current_owner != lease_owner:
            raise DocumentWriteIntentError("Document write intent is currently leased")

    lease_deadline = now + timedelta(seconds=int(lease_seconds))
    lease_expiry = lease_deadline if is_postgres() else lease_deadline.isoformat()
    db.execute(
        """UPDATE document_write_intents
           SET lease_owner=?,lease_expires_at=?,
               attempt_count=attempt_count+1,updated_at=CURRENT_TIMESTAMP
           WHERE id=? AND company_id=? AND state=?""",
        (lease_owner, lease_expiry, intent_id, company_id, row["state"]),
    )
    claimed = get_document_write_intent(
        db, intent_id=intent_id, company_id=company_id
    )
    if claimed is None or claimed["lease_owner"] != lease_owner:
        raise InvalidDocumentWriteIntentTransition(
            "Document write intent lease changed concurrently"
        )
    return claimed


def transition_document_write_intent(
    db,
    *,
    intent_id: str,
    company_id: str,
    expected_state: str,
    new_state: str,
    ciphertext_sha256: str | None = None,
    error_code: str | None = None,
    lease_owner: str | None = None,
    lease_expires_at: str | None = None,
    increment_attempt: bool = False,
    expected_lease_owner: str | None = None,
) -> dict[str, Any]:
    """Perform a compare-and-set state transition inside the caller's transaction.

    Repeating the exact target state is idempotent. Identity fields are never
    changed here; PostgreSQL additionally enforces that rule with a trigger.
    """
    if expected_state not in INTENT_STATES or new_state not in INTENT_STATES:
        raise ValueError("Unknown document write intent state")
    if (
        new_state != expected_state
        and new_state not in ALLOWED_TRANSITIONS[expected_state]
    ):
        raise InvalidDocumentWriteIntentTransition(
            f"Transition {expected_state} -> {new_state} is not permitted"
        )
    if new_state == "OBJECT_WRITTEN":
        if ciphertext_sha256 is None or not _SHA256_RE.fullmatch(ciphertext_sha256):
            raise ValueError("OBJECT_WRITTEN requires a lowercase ciphertext SHA-256 digest")
    if error_code is not None and not re.fullmatch(r"[a-z0-9_.-]{1,64}", error_code):
        raise ValueError("error_code must be a short non-sensitive machine code")

    current = get_document_write_intent(
        db, intent_id=intent_id, company_id=company_id, for_update=True
    )
    if current is None:
        raise DocumentWriteIntentNotFound("Document write intent was not found")
    if expected_lease_owner is not None:
        if current["lease_owner"] != expected_lease_owner:
            raise InvalidDocumentWriteIntentTransition(
                "The document write lease has been transferred to another worker"
            )
        expires_at = current["lease_expires_at"]
        if expires_at is not None:
            if isinstance(expires_at, str):
                expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at <= datetime.now(timezone.utc):
                raise InvalidDocumentWriteIntentTransition(
                    "The document write lease has expired"
                )

    if current["state"] == new_state:
        if (
            new_state == "OBJECT_WRITTEN"
            and current["ciphertext_sha256"] != ciphertext_sha256
        ):
            raise InvalidDocumentWriteIntentTransition(
                "An already-written intent cannot change its ciphertext digest"
            )
        return current
    if current["state"] != expected_state:
        raise InvalidDocumentWriteIntentTransition(
            f"Expected {expected_state}; current state is {current['state']}"
        )

    update_sql = """UPDATE document_write_intents
        SET state=?,
            ciphertext_sha256=COALESCE(?,ciphertext_sha256),
            last_error_code=?,
            lease_owner=?,
            lease_expires_at=?,
            attempt_count=attempt_count + ?,
            committed_at=CASE WHEN ?='COMMITTED'
                              THEN COALESCE(committed_at,CURRENT_TIMESTAMP)
                              ELSE committed_at END,
            updated_at=CURRENT_TIMESTAMP
        WHERE id=? AND company_id=? AND state=?"""
    update_parameters = [
        new_state, ciphertext_sha256, error_code, lease_owner,
        lease_expires_at, 1 if increment_attempt else 0,
        new_state, intent_id, company_id, expected_state,
    ]
    if expected_lease_owner is not None:
        update_sql += " AND lease_owner=?"
        update_parameters.append(expected_lease_owner)
    updated_cursor = db.execute(update_sql, update_parameters)
    if updated_cursor.rowcount != 1:
        raise InvalidDocumentWriteIntentTransition(
            "Document write intent changed or the lease was fenced before the update"
        )
    updated = get_document_write_intent(
        db, intent_id=intent_id, company_id=company_id
    )
    if updated is None or updated["state"] != new_state:
        raise InvalidDocumentWriteIntentTransition(
            "Document write intent changed concurrently; reload before retrying"
        )
    if new_state == "OBJECT_WRITTEN" and updated["ciphertext_sha256"] != ciphertext_sha256:
        raise InvalidDocumentWriteIntentTransition(
            "Concurrent writer recorded a different ciphertext digest"
        )
    return updated

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.document_write_intents import (
    create_or_get_document_write_intent,
    document_request_fingerprint,
    transition_document_write_intent,
)
from app.documents import EncryptedDocumentStore
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def _recover_after_restart(monkeypatch, tmp_path, crash_state):
    """A fresh process recovers either durable write boundary without deleting objects."""
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    store_root = tmp_path / f"restart-{crash_state.lower()}"
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", key)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(store_root))
    company_id = "restart-company"
    plaintext = b"%PDF-1.7\\nprocess restart test\\n%%EOF"
    digest = hashlib.sha256(plaintext).hexdigest()
    document_id = uuid.uuid4().hex
    object_key = f"{document_id[:2]}/{document_id}.enc"

    with TestClient(app) as client:
        response = client.post("/api/contracts", json={
            "company_id": company_id,
            "contract_number": f"RESTART-{crash_state}",
            "title": "Process restart recovery test",
        })
        assert response.status_code == 201, response.text
        contract_id = response.json()["id"]
        created_by = "restart-test@example.com"
        fingerprint = document_request_fingerprint(
            company_id=company_id,
            contract_id=contract_id,
            version_number=1,
            operation_kind="upload",
            plaintext_sha256=digest,
            size_bytes=len(plaintext),
            media_type="application/pdf",
            original_filename="agreement.pdf",
            created_by=created_by,
        )
        with connect() as db:
            intent = create_or_get_document_write_intent(
                db,
                company_id=company_id,
                contract_id=contract_id,
                version_number=1,
                document_id=document_id,
                object_key=object_key,
                operation_kind="upload",
                idempotency_key=f"restart-key-{crash_state.lower()}-0001",
                request_fingerprint=fingerprint,
                plaintext_sha256=digest,
                size_bytes=len(plaintext),
                media_type="application/pdf",
                original_filename="agreement.pdf",
                created_by=created_by,
            )
            db.commit()
        ciphertext_digest = EncryptedDocumentStore().write(
            object_key=object_key,
            company_id=company_id,
            contract_id=contract_id,
            version_number=1,
            document_id=document_id,
            plaintext=plaintext,
        )
        if crash_state == "OBJECT_WRITTEN":
            with connect() as db:
                transition_document_write_intent(
                    db,
                    intent_id=intent["id"],
                    company_id=company_id,
                    expected_state="PREPARED",
                    new_state="OBJECT_WRITTEN",
                    ciphertext_sha256=ciphertext_digest,
                )
                db.commit()

    child = r'''import base64, json, os
from fastapi.testclient import TestClient
from app.database import connect
from app.documents import EncryptedDocumentStore
from app.main import app
intent = json.loads(os.environ["HOLDING_SMART_TEST_INTENT"])
with TestClient(app) as client:
    response = client.post(f"/api/companies/{intent['company_id']}/document-write-intents/reconcile?limit=10")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["automatic_deletion"] is False and body["counts"].get("committed") == 1, body
with connect() as db:
    row = db.execute("SELECT id,intent_id,object_key,sha256 FROM contract_documents WHERE intent_id=?", (intent["id"],)).fetchone()
    state = db.execute("SELECT state FROM document_write_intents WHERE id=? AND company_id=?", (intent["id"], intent["company_id"])).fetchone()
    assert state is not None and state["state"] == "COMMITTED"
    assert row is not None and row["id"] == intent["document_id"] and row["object_key"] == intent["object_key"] and row["sha256"] == intent["sha256"]
restored = EncryptedDocumentStore().read(object_key=intent["object_key"], company_id=intent["company_id"], contract_id=intent["contract_id"], version_number=1, document_id=intent["document_id"])
assert restored == base64.b64decode(intent["plaintext_b64"])
print("PROCESS_RESTART_RECOVERY_OK")
'''
    payload = {
        "id": intent["id"], "company_id": company_id,
        "contract_id": contract_id, "document_id": document_id,
        "object_key": object_key, "sha256": digest,
        "plaintext_b64": base64.b64encode(plaintext).decode("ascii"),
    }
    environment = os.environ.copy()
    environment["HOLDING_SMART_TEST_INTENT"] = json.dumps(payload)
    completed = subprocess.run(
        [sys.executable, "-c", child], cwd=Path(__file__).resolve().parents[1],
        env=environment, capture_output=True, text=True, timeout=45, check=False,
    )
    assert completed.returncode == 0, completed.stdout + "\\n" + completed.stderr
    assert "PROCESS_RESTART_RECOVERY_OK" in completed.stdout
    assert EncryptedDocumentStore().exists(object_key)


@pytest.mark.parametrize("crash_state", ["PREPARED", "OBJECT_WRITTEN"])
def test_both_crash_windows(crash_state, monkeypatch, tmp_path):
    _recover_after_restart(monkeypatch, tmp_path, crash_state)

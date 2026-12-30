"""PostgreSQL 16 recovery-worker concurrency and retry coverage."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event
import hashlib
import os
import uuid


import pytest
psycopg = pytest.importorskip("psycopg", reason="PostgreSQL integration tests require psycopg.")
from psycopg.rows import dict_row
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import connect, is_postgres
from app.documents import EncryptedDocumentStore
from app.main import app

pytestmark = pytest.mark.skipif(
    not is_postgres(), reason="PostgreSQL integration tests require DATABASE_URL."
)


def _provision_manager(client: TestClient, company: str):
    email = f"reconcile-{uuid.uuid4().hex[:12]}@example.com"
    password = "Reconcile-Postgres-Manager-2026!"
    create_user_membership(email, "Document Reconciliation Manager", password, company, "senior_manager")
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": "Bearer " + login.json()["access_token"]}, email


def _create_intent(company: str, contract_id: int, created_by: str):
    plaintext = b"%PDF-1.7\npostgres reconciliation test\n%%EOF"
    document_id = uuid.uuid4().hex
    object_key = f"{document_id[:2]}/{document_id}.enc"
    digest = hashlib.sha256(plaintext).hexdigest()
    fingerprint = hashlib.sha256(
        f"{company}:{contract_id}:{document_id}:{digest}:{created_by}".encode()
    ).hexdigest()
    with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
        admin.execute(
            """INSERT INTO public.document_write_intents(
                   id,company_id,contract_id,version_number,document_id,object_key,
                   operation_kind,idempotency_key,request_fingerprint,plaintext_sha256,
                   size_bytes,media_type,original_filename,created_by,state
               ) VALUES(%s,%s,%s,1,%s,%s,'upload',%s,%s,%s,%s,'application/pdf',
                        'reconciliation.pdf',%s,'PREPARED')""",
            (
                uuid.uuid4().hex, company, contract_id, document_id, object_key,
                "pg-reconcile-" + uuid.uuid4().hex[:24], fingerprint, digest,
                len(plaintext), created_by,
            ),
        )
        row = admin.execute(
            """SELECT id,company_id,contract_id,version_number,document_id,object_key
               FROM public.document_write_intents WHERE company_id=%s AND document_id=%s""",
            (company, document_id),
        ).fetchone()
    intent = {
        "id": row[0], "company_id": row[1], "contract_id": row[2],
        "version_number": row[3], "document_id": row[4], "object_key": row[5],
    }
    EncryptedDocumentStore().write(
        object_key=object_key,
        company_id=company,
        contract_id=contract_id,
        version_number=1,
        document_id=document_id,
        plaintext=plaintext,
    )
    return intent


def test_postgres_two_concurrent_reconcilers_use_one_lease_and_one_commit(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "encrypted-documents"))
    company = "pg-reconcile-" + uuid.uuid4().hex[:10]

    with TestClient(app) as client:
        headers, manager_email = _provision_manager(client, company)
        contract_response = client.post(
            "/api/contracts",
            headers=headers,
            json={
                "company_id": company,
                "contract_number": "RECON-" + uuid.uuid4().hex[:8],
                "title": "آزمون هم‌زمانی بازیابی سند",
            },
        )
        assert contract_response.status_code == 201, contract_response.text
        contract = contract_response.json()
        intent = _create_intent(company, contract["id"], manager_email)

        original_read = EncryptedDocumentStore.read
        read_started = Event()
        release_read = Event()

        def pause_first_read(self, **kwargs):
            read_started.set()
            if not release_read.wait(timeout=20):
                raise TimeoutError("concurrent reconciler test timed out")
            return original_read(self, **kwargs)

        monkeypatch.setattr(EncryptedDocumentStore, "read", pause_first_read)
        url = f"/api/companies/{company}/document-write-intents/reconcile?limit=10"
        with ThreadPoolExecutor(max_workers=1) as executor:
            first_future = executor.submit(client.post, url, headers=headers)
            assert read_started.wait(timeout=15), "first reconciler did not claim the intent"
            second = client.post(url, headers=headers)
            assert second.status_code == 200, second.text
            assert second.json()["counts"] == {"busy_or_changed": 1}
            release_read.set()
            first = first_future.result(timeout=45)

        assert first.status_code == 200, first.text
        assert first.json()["counts"] == {"committed": 1}
        documents = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id={company}",
            headers=headers,
        )
        assert documents.status_code == 200, documents.text
        assert len([item for item in documents.json() if item.get("id") == intent["document_id"]]) == 1

        audit = client.get(f"/api/audit?company_id={company}&limit=100", headers=headers)
        assert audit.status_code == 200, audit.text
        reconciled = [
            event for event in audit.json()
            if event["action"] == "contract.document_reconciled"
            and event["entity_id"] == intent["document_id"]
        ]
        assert len(reconciled) == 1


def test_postgres_reconciler_storage_io_failure_sets_backoff_and_recovers(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "encrypted-documents"))
    company = "pg-retry-" + uuid.uuid4().hex[:10]

    with TestClient(app) as client:
        headers, manager_email = _provision_manager(client, company)
        contract_response = client.post(
            "/api/contracts",
            headers=headers,
            json={
                "company_id": company,
                "contract_number": "RETRY-" + uuid.uuid4().hex[:8],
                "title": "آزمون retry موقت مخزن سند",
            },
        )
        assert contract_response.status_code == 201, contract_response.text
        contract = contract_response.json()
        intent = _create_intent(company, contract["id"], manager_email)

        original_read = EncryptedDocumentStore.read
        attempts = 0

        def fail_once(self, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise OSError("temporary storage read failure")
            return original_read(self, **kwargs)

        monkeypatch.setattr(EncryptedDocumentStore, "read", fail_once)
        url = f"/api/companies/{company}/document-write-intents/reconcile?limit=10"
        first = client.post(url, headers=headers)
        assert first.status_code == 200, first.text
        assert first.json()["counts"] == {"retryable_error": 1}

        with psycopg.connect(
            os.environ["DATABASE_ADMIN_URL"], row_factory=dict_row
        ) as admin:
            current = admin.execute(
                """SELECT state,lease_owner,next_attempt_at,last_error_code
                   FROM public.document_write_intents WHERE id=%s AND company_id=%s""",
                (intent["id"], company),
            ).fetchone()
            assert current["state"] == "PREPARED"
            assert current["lease_owner"] is None
            assert current["last_error_code"] == "reconcile_storage_io_retry"
            from datetime import datetime, timezone
            assert current["next_attempt_at"] > datetime.now(timezone.utc)

        early = client.post(url, headers=headers)
        assert early.status_code == 200, early.text
        assert early.json()["checked"] == 0

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            admin.execute(
                "UPDATE public.document_write_intents SET next_attempt_at=CURRENT_TIMESTAMP - INTERVAL '1 second' WHERE id=%s AND company_id=%s",
                (intent["id"], company),
            )
        final = client.post(url, headers=headers)
        assert final.status_code == 200, final.text
        assert final.json()["counts"] == {"committed": 1}
        assert attempts == 2

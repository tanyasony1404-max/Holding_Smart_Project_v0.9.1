from __future__ import annotations

import base64
import hashlib
import json
import sqlite3

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.document_write_intents import (
    DocumentWriteIntentError,
    IdempotencyFingerprintMismatch,
    InvalidDocumentWriteIntentTransition,
    claim_document_write_intent,
    create_or_get_document_write_intent,
    document_request_fingerprint,
    get_document_write_intent,
    transition_document_write_intent,
)
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def configure_document_store(monkeypatch, root):
    key = base64.urlsafe_b64encode(
        b"0123456789abcdef0123456789abcdef"
    ).decode("ascii")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", key)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(root))


def _intent_values(contract_id: int, *, key: str | None = "test-upload-key-0001"):
    plaintext = b"%PDF-1.7\\ncontract attachment\\n%%EOF"
    plaintext_digest = hashlib.sha256(plaintext).hexdigest()
    filename = "agreement.pdf"
    media_type = "application/pdf"
    created_by = "intent-test@example.com"
    fingerprint = document_request_fingerprint(
        company_id="intent-company",
        contract_id=contract_id,
        version_number=1,
        operation_kind="upload",
        plaintext_sha256=plaintext_digest,
        size_bytes=len(plaintext),
        media_type=media_type,
        original_filename=filename,
        created_by=created_by,
    )
    return {
        "company_id": "intent-company",
        "contract_id": contract_id,
        "version_number": 1,
        "document_id": "b" * 32,
        "object_key": "bb/" + ("b" * 32) + ".enc",
        "operation_kind": "upload",
        "idempotency_key": key,
        "request_fingerprint": fingerprint,
        "plaintext_sha256": plaintext_digest,
        "size_bytes": len(plaintext),
        "media_type": media_type,
        "original_filename": filename,
        "created_by": created_by,
    }


def _create_contract(client):
    response = client.post(
        "/api/contracts",
        json={
            "company_id": "intent-company",
            "contract_number": "INTENT-001",
            "title": "قرارداد آزمون ثبت پایدار سند",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_document_write_intent_state_machine_is_forward_only():
    with TestClient(app) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])

        with connect() as db:
            intent = create_or_get_document_write_intent(db, **values)
            db.commit()
            assert intent["state"] == "PREPARED"

        ciphertext_digest = hashlib.sha256(b"encrypted object bytes").hexdigest()
        with connect() as db:
            written = transition_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id="intent-company",
                expected_state="PREPARED",
                new_state="OBJECT_WRITTEN",
                ciphertext_sha256=ciphertext_digest,
            )
            db.commit()
            assert written["state"] == "OBJECT_WRITTEN"
            assert written["ciphertext_sha256"] == ciphertext_digest

        # A retry of the same transition is safe and cannot change the hash.
        with connect() as db:
            replay = transition_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id="intent-company",
                expected_state="PREPARED",
                new_state="OBJECT_WRITTEN",
                ciphertext_sha256=ciphertext_digest,
            )
            assert replay["state"] == "OBJECT_WRITTEN"
            with pytest.raises(InvalidDocumentWriteIntentTransition):
                transition_document_write_intent(
                    db,
                    intent_id=intent["id"],
                    company_id="intent-company",
                    expected_state="OBJECT_WRITTEN",
                    new_state="OBJECT_WRITTEN",
                    ciphertext_sha256=hashlib.sha256(b"different bytes").hexdigest(),
                )

            committed = transition_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id="intent-company",
                expected_state="OBJECT_WRITTEN",
                new_state="COMMITTED",
            )
            db.commit()
            assert committed["state"] == "COMMITTED"
            assert committed["committed_at"] is not None

        with connect() as db:
            with pytest.raises(InvalidDocumentWriteIntentTransition):
                transition_document_write_intent(
                    db,
                    intent_id=intent["id"],
                    company_id="intent-company",
                    expected_state="COMMITTED",
                    new_state="CLEANUP_PENDING",
                )
            assert get_document_write_intent(
                db, intent_id=intent["id"], company_id="another-company"
            ) is None


def test_document_write_intent_idempotency_key_replays_only_same_fingerprint():
    with TestClient(app) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])
        with connect() as db:
            first = create_or_get_document_write_intent(db, **values)
            db.commit()

        with connect() as db:
            replay = create_or_get_document_write_intent(
                db,
                **{
                    **values,
                    "document_id": "c" * 32,
                    "object_key": "cc/" + ("c" * 32) + ".enc",
                },
            )
            assert replay["id"] == first["id"]
            assert replay["document_id"] == first["document_id"]
            with pytest.raises(IdempotencyFingerprintMismatch):
                create_or_get_document_write_intent(
                    db,
                    **{
                        **values,
                        "request_fingerprint": hashlib.sha256(b"different payload").hexdigest(),
                    },
                )


def test_document_write_intent_identity_and_delete_are_protected():
    with TestClient(app) as client:
        contract = _create_contract(client)
        with connect() as db:
            intent = create_or_get_document_write_intent(db, **_intent_values(contract["id"]))
            db.commit()

        with connect() as db:
            with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
                db.execute(
                    "UPDATE document_write_intents SET object_key=? WHERE id=?",
                    ("dd/" + ("d" * 32) + ".enc", intent["id"]),
                )
            db.rollback()

        with connect() as db:
            with pytest.raises(sqlite3.IntegrityError, match="history is immutable"):
                db.execute(
                    "DELETE FROM document_write_intents WHERE id=?", (intent["id"],)
                )
            db.rollback()

        with connect() as db:
            row = get_document_write_intent(
                db, intent_id=intent["id"], company_id="intent-company"
            )
            assert row is not None
            assert row["object_key"] == intent["object_key"]


def test_document_write_intent_lease_prevents_parallel_claim_and_allows_owner_renewal():
    with TestClient(app) as client:
        contract = _create_contract(client)
        with connect() as db:
            intent = create_or_get_document_write_intent(
                db, **_intent_values(contract["id"])
            )
            db.commit()

        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            claimed = claim_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id="intent-company",
                lease_owner="worker-test-owner-0001",
                lease_seconds=120,
            )
            db.commit()
            assert claimed["lease_owner"] == "worker-test-owner-0001"
            assert claimed["attempt_count"] == 1

        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            with pytest.raises(DocumentWriteIntentError, match="currently leased"):
                claim_document_write_intent(
                    db,
                    intent_id=intent["id"],
                    company_id="intent-company",
                    lease_owner="worker-test-owner-0002",
                    lease_seconds=120,
                )
            db.rollback()

        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            renewed = claim_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id="intent-company",
                lease_owner="worker-test-owner-0001",
                lease_seconds=180,
            )
            db.commit()
            assert renewed["lease_owner"] == "worker-test-owner-0001"
            assert renewed["attempt_count"] == 2
            with pytest.raises(InvalidDocumentWriteIntentTransition, match="transferred"):
                transition_document_write_intent(
                    db,
                    intent_id=intent["id"],
                    company_id="intent-company",
                    expected_state="PREPARED",
                    new_state="OBJECT_WRITTEN",
                    ciphertext_sha256=hashlib.sha256(b"ciphertext").hexdigest(),
                    lease_owner="worker-test-owner-0002",
                    lease_expires_at=renewed["lease_expires_at"],
                    expected_lease_owner="worker-test-owner-0002",
                )

            written = transition_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id="intent-company",
                expected_state="PREPARED",
                new_state="OBJECT_WRITTEN",
                ciphertext_sha256=hashlib.sha256(b"ciphertext").hexdigest(),
                lease_owner="worker-test-owner-0001",
                lease_expires_at=renewed["lease_expires_at"],
                expected_lease_owner="worker-test-owner-0001",
            )
            db.commit()
            assert written["state"] == "OBJECT_WRITTEN"
            assert written["lease_owner"] == "worker-test-owner-0001"



def test_document_write_intent_ciphertext_digest_and_commit_time_are_immutable():
    with TestClient(app) as client:
        contract = _create_contract(client)
        with connect() as db:
            intent = create_or_get_document_write_intent(
                db, **_intent_values(contract["id"])
            )
            transition_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id="intent-company",
                expected_state="PREPARED",
                new_state="OBJECT_WRITTEN",
                ciphertext_sha256=hashlib.sha256(b"first ciphertext").hexdigest(),
            )
            db.commit()

        with connect() as db:
            with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
                db.execute(
                    "UPDATE document_write_intents SET ciphertext_sha256=? WHERE id=?",
                    (hashlib.sha256(b"replacement ciphertext").hexdigest(), intent["id"]),
                )
            db.rollback()

        with connect() as db:
            transition_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id="intent-company",
                expected_state="OBJECT_WRITTEN",
                new_state="COMMITTED",
            )
            db.commit()

        with connect() as db:
            with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
                db.execute(
                    "UPDATE document_write_intents SET committed_at=? WHERE id=?",
                    ("2099-01-01T00:00:00+00:00", intent["id"]),
                )
            db.rollback()


def test_supervisor_reconciler_finalizes_valid_prepared_object(monkeypatch, tmp_path):
    from app.documents import EncryptedDocumentStore

    store_root = tmp_path / "reconcile-store"
    configure_document_store(monkeypatch, store_root)
    with TestClient(app) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])
        with connect() as db:
            intent = create_or_get_document_write_intent(db, **values)
            db.commit()

        plaintext = b"%PDF-1.7\\ncontract attachment\\n%%EOF"
        store = EncryptedDocumentStore()
        ciphertext_digest = store.write(
            object_key=intent["object_key"],
            company_id="intent-company",
            contract_id=contract["id"],
            version_number=1,
            document_id=intent["document_id"],
            plaintext=plaintext,
        )
        response = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        )
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["checked"] == 1
        assert result["counts"]["committed"] == 1
        assert result["automatic_deletion"] is False

    with connect() as db:
        reconciled = get_document_write_intent(
            db, intent_id=intent["id"], company_id="intent-company"
        )
        row = db.execute(
            "SELECT id,object_key,intent_id,sha256,size_bytes FROM contract_documents WHERE intent_id=?",
            (intent["id"],),
        ).fetchone()
        assert reconciled["state"] == "COMMITTED"
        assert reconciled["ciphertext_sha256"] == ciphertext_digest
        assert row is not None
        assert row["id"] == intent["document_id"]
        assert row["object_key"] == intent["object_key"]
        assert row["intent_id"] == intent["id"]
        assert row["sha256"] == intent["plaintext_sha256"]
        assert row["size_bytes"] == intent["size_bytes"]
    assert store.exists(intent["object_key"])


def test_supervisor_reconciler_leaves_prepared_intent_without_object_for_client_retry(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "reconcile-awaiting-store")
    with TestClient(app) as client:
        contract = _create_contract(client)
        with connect() as db:
            intent = create_or_get_document_write_intent(
                db, **_intent_values(contract["id"])
            )
            db.commit()

        response = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        )
        assert response.status_code == 200, response.text
        assert response.json()["counts"]["awaiting_object"] == 1

    with connect() as db:
        current = get_document_write_intent(
            db, intent_id=intent["id"], company_id="intent-company"
        )
        assert current["state"] == "PREPARED"
        assert current["lease_owner"] is None
        assert current["lease_expires_at"] is None


def test_supervisor_reconciler_quarantines_missing_object_after_object_written(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "reconcile-missing-store")
    with TestClient(app) as client:
        contract = _create_contract(client)
        with connect() as db:
            intent = create_or_get_document_write_intent(
                db, **_intent_values(contract["id"])
            )
            transition_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id="intent-company",
                expected_state="PREPARED",
                new_state="OBJECT_WRITTEN",
                ciphertext_sha256=hashlib.sha256(b"expected ciphertext").hexdigest(),
            )
            db.commit()

        response = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        )
        assert response.status_code == 200, response.text
        assert response.json()["counts"]["quarantined"] == 1

    with connect() as db:
        current = get_document_write_intent(
            db, intent_id=intent["id"], company_id="intent-company"
        )
        assert current["state"] == "QUARANTINED"
        assert current["last_error_code"] == "reconcile_written_object_missing"
        audit = db.execute(
            """SELECT action,details_json FROM audit_events
               WHERE company_id=? AND entity_type='document_write_intent'
                 AND entity_id=? ORDER BY id DESC LIMIT 1""",
            ("intent-company", intent["id"]),
        ).fetchone()
        assert audit is not None
        assert audit["action"] == "contract.document_write_quarantined"
        details = json.loads(audit["details_json"])
        assert details["error_code"] == "reconcile_written_object_missing"
        assert details["previous_state"] == "OBJECT_WRITTEN"



def test_supervisor_reconciler_quarantines_plaintext_hash_mismatch_without_deleting_object(
    monkeypatch, tmp_path
):
    from app.documents import EncryptedDocumentStore

    store_root = tmp_path / "reconcile-mismatch-store"
    configure_document_store(monkeypatch, store_root)
    with TestClient(app) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])
        with connect() as db:
            intent = create_or_get_document_write_intent(db, **values)
            db.commit()

        store = EncryptedDocumentStore()
        store.write(
            object_key=intent["object_key"],
            company_id="intent-company",
            contract_id=contract["id"],
            version_number=1,
            document_id=intent["document_id"],
            plaintext=b"%PDF-1.7\\nDIFFERENT payload\\n%%EOF",
        )
        response = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        )
        assert response.status_code == 200, response.text
        assert response.json()["counts"]["quarantined"] == 1

    with connect() as db:
        current = get_document_write_intent(
            db, intent_id=intent["id"], company_id="intent-company"
        )
        metadata_count = db.execute(
            "SELECT COUNT(*) AS total FROM contract_documents WHERE intent_id=?",
            (intent["id"],),
        ).fetchone()["total"]
        assert current["state"] == "QUARANTINED"
        assert current["last_error_code"] == "reconcile_plaintext_hash_mismatch"
        assert metadata_count == 0
        audit = db.execute(
            """SELECT action,details_json FROM audit_events
               WHERE company_id=? AND entity_type='document_write_intent'
                 AND entity_id=? ORDER BY id DESC LIMIT 1""",
            ("intent-company", intent["id"]),
        ).fetchone()
        assert audit is not None
        assert audit["action"] == "contract.document_write_quarantined"
        assert json.loads(audit["details_json"])["error_code"] == "reconcile_plaintext_hash_mismatch"
    assert store.exists(intent["object_key"])



def test_supervisor_reconciler_marks_stale_version_cleanup_pending_and_audits_without_deleting(
    monkeypatch, tmp_path
):
    from app.documents import EncryptedDocumentStore

    store_root = tmp_path / "reconcile-stale-version-store"
    configure_document_store(monkeypatch, store_root)
    with TestClient(app) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])
        with connect() as db:
            intent = create_or_get_document_write_intent(db, **values)
            db.commit()

        plaintext = b"%PDF-1.7\\ncontract attachment\\n%%EOF"
        store = EncryptedDocumentStore()
        store.write(
            object_key=intent["object_key"],
            company_id="intent-company",
            contract_id=contract["id"],
            version_number=1,
            document_id=intent["document_id"],
            plaintext=plaintext,
        )

        revised = client.post(
            f"/api/contracts/{contract['id']}/versions?company_id=intent-company",
            json={
                "title": "نسخه دوم قرارداد",
                "body": "متن اصلاحی مستقل",
                "created_by": "intent-test@example.com",
            },
        )
        assert revised.status_code == 201, revised.text

        response = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        )
        assert response.status_code == 200, response.text
        assert response.json()["counts"]["cleanup_pending"] == 1
        assert response.json()["automatic_deletion"] is False

    with connect() as db:
        current = get_document_write_intent(
            db, intent_id=intent["id"], company_id="intent-company"
        )
        metadata_count = db.execute(
            "SELECT COUNT(*) AS total FROM contract_documents WHERE intent_id=?",
            (intent["id"],),
        ).fetchone()["total"]
        audit = db.execute(
            """SELECT action,details_json FROM audit_events
               WHERE company_id=? AND entity_type='document_write_intent'
                 AND entity_id=? ORDER BY id DESC LIMIT 1""",
            ("intent-company", intent["id"]),
        ).fetchone()
        assert current["state"] == "CLEANUP_PENDING"
        assert current["last_error_code"] == "reconcile_contract_version_not_current"
        assert metadata_count == 0
        assert audit is not None
        assert audit["action"] == "contract.document_write_cleanup_pending"
        details = json.loads(audit["details_json"])
        assert details["error_code"] == "reconcile_contract_version_not_current"
        assert details["previous_state"] == "PREPARED"
    assert store.exists(intent["object_key"])


def test_supervisor_reconciler_recovers_after_commit_acknowledgement_is_lost(
    monkeypatch, tmp_path
):
    """A committed transaction must be detected after its acknowledgement is lost."""
    import app.documents as documents_module
    from app.documents import EncryptedDocumentStore

    configure_document_store(monkeypatch, tmp_path / "reconcile-ambiguous-commit-store")
    with TestClient(app) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])
        with connect() as db:
            intent = create_or_get_document_write_intent(db, **values)
            db.commit()

        store = EncryptedDocumentStore()
        store.write(
            object_key=intent["object_key"],
            company_id="intent-company",
            contract_id=contract["id"],
            version_number=1,
            document_id=intent["document_id"],
            plaintext=b"%PDF-1.7\\ncontract attachment\\n%%EOF",
        )

        real_connect = documents_module.connect
        explicit_commits = 0
        fault_injected = False

        class CommitAcknowledgementLoss:
            def __init__(self, connection):
                self.connection = connection

            def __enter__(self):
                self.connection.__enter__()
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return self.connection.__exit__(exc_type, exc_value, traceback)

            def __getattr__(self, name):
                return getattr(self.connection, name)

            def commit(self):
                nonlocal explicit_commits, fault_injected
                self.connection.commit()
                explicit_commits += 1
                # The first explicit commit reserves the lease. The second is
                # the final metadata + audit + COMMITTED transaction.
                if explicit_commits == 2 and not fault_injected:
                    fault_injected = True
                    raise OSError("simulated lost COMMIT acknowledgement")

        def flaky_connect(*args, **kwargs):
            return CommitAcknowledgementLoss(real_connect(*args, **kwargs))

        monkeypatch.setattr(documents_module, "connect", flaky_connect)
        response = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        )
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["counts"]["committed_after_reconnect"] == 1
        assert fault_injected is True

    with connect() as db:
        current = get_document_write_intent(
            db, intent_id=intent["id"], company_id="intent-company"
        )
        metadata = db.execute(
            "SELECT id,intent_id FROM contract_documents WHERE intent_id=?",
            (intent["id"],),
        ).fetchone()
        assert current["state"] == "COMMITTED"
        assert metadata is not None
        assert metadata["id"] == intent["document_id"]
        assert metadata["intent_id"] == intent["id"]


def test_document_reconciler_identity_can_only_reconcile_its_assigned_company(
    monkeypatch, tmp_path
):
    from app.auth import create_user_membership
    from app.documents import EncryptedDocumentStore

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    configure_document_store(monkeypatch, tmp_path / "service-reconcile-store")
    manager_email = "reconcile-manager@example.com"
    manager_password = "Reconcile-Manager-Password-2026!"
    service_email = "reconciler-service@example.com"
    service_password = "Reconciler-Service-Password-2026!"

    with TestClient(app) as client:
        create_user_membership(
            manager_email, "Reconciliation Manager", manager_password,
            "intent-company", "senior_manager"
        )
        create_user_membership(
            service_email, "Document Reconciler Service", service_password,
            "intent-company", "document_reconciler"
        )
        manager_login = client.post(
            "/api/auth/login",
            json={"email": manager_email, "password": manager_password},
        )
        assert manager_login.status_code == 200, manager_login.text
        manager_headers = {
            "Authorization": "Bearer " + manager_login.json()["access_token"]
        }
        contract_response = client.post(
            "/api/contracts",
            headers=manager_headers,
            json={
                "company_id": "intent-company",
                "contract_number": "SERVICE-RECON-001",
                "title": "قرارداد آزمون هویت سرویس بازیابی",
            },
        )
        assert contract_response.status_code == 201, contract_response.text
        contract = contract_response.json()

        service_login = client.post(
            "/api/auth/login",
            json={"email": service_email, "password": service_password},
        )
        assert service_login.status_code == 200, service_login.text
        service_headers = {
            "Authorization": "Bearer " + service_login.json()["access_token"]
        }
        denied_write = client.post(
            "/api/contracts",
            headers=service_headers,
            json={
                "company_id": "intent-company",
                "contract_number": "SERVICE-MUST-NOT-CREATE",
                "title": "این درخواست باید رد شود",
            },
        )
        assert denied_write.status_code == 403, denied_write.text
        denied_other_company = client.post(
            "/api/companies/another-company/document-write-intents/reconcile?limit=10",
            headers=service_headers,
        )
        assert denied_other_company.status_code == 403, denied_other_company.text

        values = _intent_values(contract["id"])
        values["created_by"] = manager_email
        values["request_fingerprint"] = document_request_fingerprint(
            company_id=values["company_id"],
            contract_id=values["contract_id"],
            version_number=values["version_number"],
            operation_kind=values["operation_kind"],
            plaintext_sha256=values["plaintext_sha256"],
            size_bytes=values["size_bytes"],
            media_type=values["media_type"],
            original_filename=values["original_filename"],
            created_by=manager_email,
        )
        with connect() as db:
            intent = create_or_get_document_write_intent(db, **values)
            db.commit()

        plaintext = b"%PDF-1.7\\ncontract attachment\\n%%EOF"
        store = EncryptedDocumentStore()
        ciphertext_digest = store.write(
            object_key=intent["object_key"],
            company_id="intent-company",
            contract_id=contract["id"],
            version_number=1,
            document_id=intent["document_id"],
            plaintext=plaintext,
        )
        result = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10",
            headers=service_headers,
        )
        assert result.status_code == 200, result.text
        assert result.json()["counts"]["committed"] == 1
        assert result.json()["automatic_deletion"] is False

    with connect() as db:
        current = get_document_write_intent(
            db, intent_id=intent["id"], company_id="intent-company"
        )
        assert current["state"] == "COMMITTED"
        assert current["ciphertext_sha256"] == ciphertext_digest


def test_reconciler_storage_io_failure_releases_lease_and_defers_retry(
    monkeypatch, tmp_path
):
    """Transient filesystem failures must not strand a live lease or hot-loop."""
    import app.documents as documents_module
    from datetime import datetime, timezone
    from app.documents import EncryptedDocumentStore

    configure_document_store(monkeypatch, tmp_path / "reconcile-storage-retry-store")
    with TestClient(app) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])
        with connect() as db:
            intent = create_or_get_document_write_intent(db, **values)
            db.commit()

        store = EncryptedDocumentStore()
        store.write(
            object_key=intent["object_key"],
            company_id="intent-company",
            contract_id=contract["id"],
            version_number=1,
            document_id=intent["document_id"],
            plaintext=b"%PDF-1.7\\ncontract attachment\\n%%EOF",
        )
        real_read = EncryptedDocumentStore.read
        attempts = 0

        def fail_once(self, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise OSError("temporary encrypted-store read failure")
            return real_read(self, **kwargs)

        monkeypatch.setattr(EncryptedDocumentStore, "read", fail_once)
        first = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        )
        assert first.status_code == 200, first.text
        assert first.json()["counts"] == {"retryable_error": 1}

        with connect() as db:
            current = get_document_write_intent(
                db, intent_id=intent["id"], company_id="intent-company"
            )
            assert current["state"] == "PREPARED"
            assert current["lease_owner"] is None
            assert current["lease_expires_at"] is None
            assert current["last_error_code"] == "reconcile_storage_io_retry"
            next_attempt = datetime.fromisoformat(
                current["next_attempt_at"].replace("Z", "+00:00")
            )
            if next_attempt.tzinfo is None:
                next_attempt = next_attempt.replace(tzinfo=timezone.utc)
            assert next_attempt > datetime.now(timezone.utc)

        # A second poll before the backoff deadline must not claim the same row.
        early = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        )
        assert early.status_code == 200, early.text
        assert early.json()["checked"] == 0

        with connect() as db:
            db.execute(
                "UPDATE document_write_intents SET next_attempt_at='2000-01-01 00:00:00' WHERE id=?",
                (intent["id"],),
            )
            db.commit()

        final = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        )
        assert final.status_code == 200, final.text
        assert final.json()["counts"] == {"committed": 1}

    with connect() as db:
        current = get_document_write_intent(
            db, intent_id=intent["id"], company_id="intent-company"
        )
        metadata_count = db.execute(
            "SELECT COUNT(*) AS total FROM contract_documents WHERE intent_id=?",
            (intent["id"],),
        ).fetchone()["total"]
        audit_count = db.execute(
            """SELECT COUNT(*) AS total FROM audit_events
               WHERE company_id=? AND entity_type='contract_document'
                 AND entity_id=? AND action='contract.document_reconciled'""",
            ("intent-company", intent["document_id"]),
        ).fetchone()["total"]
        assert current["state"] == "COMMITTED"
        assert metadata_count == 1
        assert audit_count == 1
        assert attempts == 2


def test_two_concurrent_reconcilers_cannot_finalize_one_intent_twice(
    monkeypatch, tmp_path
):
    """The second supervisor sees a live lease while the first finishes I/O."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event, Lock
    from app.documents import EncryptedDocumentStore

    configure_document_store(monkeypatch, tmp_path / "parallel-reconcile-store")
    with TestClient(app) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])
        with connect() as db:
            intent = create_or_get_document_write_intent(db, **values)
            db.commit()

        store = EncryptedDocumentStore()
        store.write(
            object_key=intent["object_key"],
            company_id="intent-company",
            contract_id=contract["id"],
            version_number=1,
            document_id=intent["document_id"],
            plaintext=b"%PDF-1.7\\ncontract attachment\\n%%EOF",
        )
        real_read = EncryptedDocumentStore.read
        read_started = Event()
        allow_read_to_finish = Event()
        call_lock = Lock()
        read_calls = 0

        def block_first_read(self, **kwargs):
            nonlocal read_calls
            with call_lock:
                read_calls += 1
                call_number = read_calls
            if call_number == 1:
                read_started.set()
                if not allow_read_to_finish.wait(timeout=15):
                    raise TimeoutError("test did not release first reconciler")
            return real_read(self, **kwargs)

        monkeypatch.setattr(EncryptedDocumentStore, "read", block_first_read)
        url = "/api/companies/intent-company/document-write-intents/reconcile?limit=10"
        with ThreadPoolExecutor(max_workers=1) as executor:
            first_future = executor.submit(client.post, url)
            assert read_started.wait(timeout=10), "first reconciler did not acquire the lease"
            second = client.post(url)
            assert second.status_code == 200, second.text
            assert second.json()["counts"] == {"busy_or_changed": 1}
            allow_read_to_finish.set()
            first = first_future.result(timeout=30)

        assert first.status_code == 200, first.text
        assert first.json()["counts"] == {"committed": 1}

    with connect() as db:
        current = get_document_write_intent(
            db, intent_id=intent["id"], company_id="intent-company"
        )
        metadata_count = db.execute(
            "SELECT COUNT(*) AS total FROM contract_documents WHERE intent_id=?",
            (intent["id"],),
        ).fetchone()["total"]
        audit_count = db.execute(
            """SELECT COUNT(*) AS total FROM audit_events
               WHERE company_id=? AND entity_type='contract_document'
                 AND entity_id=? AND action='contract.document_reconciled'""",
            ("intent-company", intent["document_id"]),
        ).fetchone()["total"]
        assert current["state"] == "COMMITTED"
        assert current["lease_owner"] is None
        assert metadata_count == 1
        assert audit_count == 1
        assert read_calls == 1


def test_reconciler_batch_prefers_unleased_due_intents_over_older_busy_leases(
    monkeypatch, tmp_path
):
    """An old live lease must not consume the whole supervisor batch limit."""
    from app.document_write_intents import claim_document_write_intent
    from app.documents import EncryptedDocumentStore

    configure_document_store(monkeypatch, tmp_path / "reconcile-batch-priority-store")
    with TestClient(app) as client:
        first_contract = _create_contract(client)
        second_contract_response = client.post(
            "/api/contracts",
            json={
                "company_id": "intent-company",
                "contract_number": "INTENT-002",
                "title": "قرارداد دوم آزمون اولویت batch",
            },
        )
        assert second_contract_response.status_code == 201, second_contract_response.text

        older_values = _intent_values(first_contract["id"], key="busy-intent-key-0001")
        available_values = _intent_values(
            second_contract_response.json()["id"], key="available-intent-key-001"
        )
        available_values["document_id"] = "c" * 32
        available_values["object_key"] = "cc/" + ("c" * 32) + ".enc"
        with connect() as db:
            older = create_or_get_document_write_intent(db, **older_values)
            available = create_or_get_document_write_intent(db, **available_values)
            # The first intent is older by insertion order and owns the active lease.
            claim_document_write_intent(
                db,
                intent_id=older["id"],
                company_id="intent-company",
                lease_owner="already-running-worker-001",
                lease_seconds=180,
            )
            db.commit()

        store = EncryptedDocumentStore()
        for item, contract_id in (
            (older, first_contract["id"]),
            (available, second_contract_response.json()["id"]),
        ):
            store.write(
                object_key=item["object_key"],
                company_id="intent-company",
                contract_id=contract_id,
                version_number=1,
                document_id=item["document_id"],
                plaintext=b"%PDF-1.7\\ncontract attachment\\n%%EOF",
            )

        response = client.post(
            "/api/companies/intent-company/document-write-intents/reconcile?limit=1"
        )
        assert response.status_code == 200, response.text
        assert response.json()["counts"] == {"committed": 1}
        assert response.json()["results"][0]["intent_id"] == available["id"]

    with connect() as db:
        old_current = get_document_write_intent(
            db, intent_id=older["id"], company_id="intent-company"
        )
        available_current = get_document_write_intent(
            db, intent_id=available["id"], company_id="intent-company"
        )
        assert old_current["state"] == "PREPARED"
        assert old_current["lease_owner"] == "already-running-worker-001"
        assert available_current["state"] == "COMMITTED"


def _raise_document_intent_audit_outage(*args, **kwargs):
    raise OSError("simulated document intent audit store outage")


def test_quarantine_audit_failure_rolls_back_state_and_releases_worker_lease(monkeypatch, tmp_path):
    from app.documents import EncryptedDocumentStore, _quarantine_document_intent

    company = "intent-company"
    configure_document_store(monkeypatch, tmp_path / "quarantine-audit-outage")
    lease_owner = "quarantine-audit-lease-0001"
    plaintext = b"%PDF-1.7\\ncontract attachment\\n%%EOF"

    with TestClient(app) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            intent = create_or_get_document_write_intent(db, **values)
            claimed = claim_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id=company,
                lease_owner=lease_owner,
            )
            db.commit()

        store = EncryptedDocumentStore()
        ciphertext_digest = store.write(
            object_key=intent["object_key"],
            company_id=company,
            contract_id=contract["id"],
            version_number=1,
            document_id=intent["document_id"],
            plaintext=plaintext,
        )
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            transition_document_write_intent(
                db,
                intent_id=intent["id"],
                company_id=company,
                expected_state="PREPARED",
                new_state="OBJECT_WRITTEN",
                ciphertext_sha256=ciphertext_digest,
                lease_owner=lease_owner,
                lease_expires_at=claimed["lease_expires_at"],
                expected_lease_owner=lease_owner,
            )
            db.commit()

        monkeypatch.setattr("app.audit.write_audit", _raise_document_intent_audit_outage)
        with pytest.raises(HTTPException) as failure:
            _quarantine_document_intent(
                intent_id=intent["id"],
                company_id=company,
                actor=None,
                error_code="encrypted_object_invalid",
                expected_lease_owner=lease_owner,
            )
        assert getattr(failure.value, "status_code", None) == 503

        with connect() as db:
            current = get_document_write_intent(
                db, intent_id=intent["id"], company_id=company
            )
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='document_write_intent'
                     AND entity_id=? AND action='contract.document_write_quarantined'""",
                (company, intent["id"]),
            ).fetchone()["n"]
        assert current["state"] == "OBJECT_WRITTEN"
        assert current["lease_owner"] is None
        assert audits == 0
        assert store.exists(intent["object_key"])


def test_reconciler_audit_failure_returns_503_and_preserves_retryable_object(monkeypatch, tmp_path):
    from app.documents import EncryptedDocumentStore

    company = "intent-company"
    configure_document_store(monkeypatch, tmp_path / "reconcile-audit-outage")
    with TestClient(app, raise_server_exceptions=False) as client:
        contract = _create_contract(client)
        values = _intent_values(contract["id"])
        with connect() as db:
            intent = create_or_get_document_write_intent(db, **values)
            db.commit()

        store = EncryptedDocumentStore()
        store.write(
            object_key=intent["object_key"],
            company_id=company,
            contract_id=contract["id"],
            version_number=1,
            document_id=intent["document_id"],
            plaintext=b"%PDF-1.7\\nintentionally mismatched content\\n%%EOF",
        )
        monkeypatch.setattr("app.audit.write_audit", _raise_document_intent_audit_outage)
        response = client.post(
            f"/api/companies/{company}/document-write-intents/reconcile?limit=10"
        )
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated document intent audit store outage" not in response.text

        with connect() as db:
            current = get_document_write_intent(
                db, intent_id=intent["id"], company_id=company
            )
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='document_write_intent'
                     AND entity_id=?""",
                (company, intent["id"]),
            ).fetchone()["n"]
        assert current["state"] == "PREPARED"
        assert current["lease_owner"] is None
        assert audits == 0
        assert store.exists(intent["object_key"])

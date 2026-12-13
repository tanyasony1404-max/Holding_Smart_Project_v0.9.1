from __future__ import annotations

import base64
import hashlib
import json
import sqlite3

import pytest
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
            "SELECT id,object_key,intent_id,sha256 FROM contract_documents WHERE intent_id=?",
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
            "SELECT id,object_key,intent_id,sha256 FROM contract_documents WHERE intent_id=?",
            (intent["id"],),
        ).fetchone()
        assert reconciled["state"] == "COMMITTED"
        assert reconciled["ciphertext_sha256"] == ciphertext_digest
        assert row is not None
        assert row["id"] == intent["document_id"]
        assert row["object_key"] == intent["object_key"]
        assert row["intent_id"] == intent["id"]
        assert row["sha256"] == intent["plaintext_sha256"]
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

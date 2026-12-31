from __future__ import annotations

import base64
import hashlib
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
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


def _login(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_intent(client, headers, company_id, *, attach_metadata=False):
    contract_response = client.post(
        "/api/contracts", headers=headers,
        json={"company_id": company_id, "contract_number": "RET-001", "title": "Retention test"},
    )
    assert contract_response.status_code == 201, contract_response.text
    contract_id = contract_response.json()["id"]
    plaintext = b"%PDF-1.7\ncleanup review object\n%%EOF"
    digest = hashlib.sha256(plaintext).hexdigest()
    document_id = uuid.uuid4().hex
    object_key = f"{document_id[:2]}/{document_id}.enc"
    created_by = "retention-test@example.com"
    fingerprint = document_request_fingerprint(
        company_id=company_id, contract_id=contract_id, version_number=1,
        operation_kind="upload", plaintext_sha256=digest, size_bytes=len(plaintext),
        media_type="application/pdf", original_filename="agreement.pdf",
        created_by=created_by,
    )
    with connect() as db:
        intent = create_or_get_document_write_intent(
            db, company_id=company_id, contract_id=contract_id, version_number=1,
            document_id=document_id, object_key=object_key, operation_kind="upload",
            idempotency_key="retention-test-" + uuid.uuid4().hex[:20],
            request_fingerprint=fingerprint, plaintext_sha256=digest,
            size_bytes=len(plaintext), media_type="application/pdf",
            original_filename="agreement.pdf", created_by=created_by,
        )
        db.commit()
    store = EncryptedDocumentStore()
    ciphertext_digest = store.write(
        object_key=object_key, company_id=company_id, contract_id=contract_id,
        version_number=1, document_id=document_id, plaintext=plaintext,
    )
    with connect() as db:
        transition_document_write_intent(
            db, intent_id=intent["id"], company_id=company_id,
            expected_state="PREPARED", new_state="OBJECT_WRITTEN",
            ciphertext_sha256=ciphertext_digest,
        )
        if attach_metadata:
            db.execute(
                """INSERT INTO contract_documents(
                       id,company_id,contract_id,version_number,object_key,
                       original_filename,media_type,size_bytes,sha256,uploaded_by,intent_id
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (document_id, company_id, contract_id, 1, object_key,
                 "agreement.pdf", "application/pdf", len(plaintext), digest,
                 created_by, intent["id"]),
            )
        transition_document_write_intent(
            db, intent_id=intent["id"], company_id=company_id,
            expected_state="OBJECT_WRITTEN", new_state="CLEANUP_PENDING",
            error_code="test_contract_version_not_current",
        )
        db.execute(
            "UPDATE document_write_intents SET updated_at=? WHERE id=? AND company_id=?",
            ((datetime.now(timezone.utc) - timedelta(days=3)).isoformat(), intent["id"], company_id),
        )
        db.commit()
    return {"intent": intent, "document_id": document_id, "object_key": object_key,
            "contract_id": contract_id, "plaintext": plaintext, "digest": digest}


def _set_policy(client, headers, company_id, days=1):
    return client.post(
        f"/api/companies/{company_id}/document-retention-policy", headers=headers,
        json={"grace_period_days": days, "reason": "Approved retention grace period"},
    )


def test_retention_review_requires_policy_and_grace_then_holds_and_retains_without_deletion(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", base64.urlsafe_b64encode(
        b"0123456789abcdef0123456789abcdef").decode("ascii"))
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "encrypted-store"))
    with TestClient(app) as client:
        create_user_membership("retention-admin@example.com", "Retention Admin",
                               "Retention-Admin-Strong-2026", "tenant-a", "senior_manager")
        headers = _login(client, "retention-admin@example.com", "Retention-Admin-Strong-2026")
        created = _create_intent(client, headers, "tenant-a")
        intent_id = created["intent"]["id"]

        no_policy = client.get("/api/companies/tenant-a/document-cleanup/candidates", headers=headers)
        assert no_policy.status_code == 200
        record = no_policy.json()["candidates"][0]
        assert "retention_policy_missing" in record["blockers"]
        assert record["eligible_for_human_review"] is False
        blocked_open = client.post(
            f"/api/companies/tenant-a/document-cleanup/intents/{intent_id}/open-review",
            headers=headers, json={"reason": "Review requested for orphan object"},
        )
        assert blocked_open.status_code == 409

        policy = _set_policy(client, headers, "tenant-a", days=1)
        assert policy.status_code == 201, policy.text
        candidates = client.get("/api/companies/tenant-a/document-cleanup/candidates", headers=headers)
        assert candidates.status_code == 200
        record = candidates.json()["candidates"][0]
        assert record["eligible_for_human_review"] is True
        assert record["object_verified"] is True
        assert record["metadata_reference_exists"] is False

        opened = client.post(
            f"/api/companies/tenant-a/document-cleanup/intents/{intent_id}/open-review",
            headers=headers, json={"reason": "Review the orphaned encrypted object"},
        )
        assert opened.status_code == 201, opened.text
        assert opened.json()["automatic_deletion"] is False

        hold = client.post(
            f"/api/companies/tenant-a/document-cleanup/intents/{intent_id}/decisions",
            headers=headers, json={"action": "HOLD_PLACED", "reason": "Preserve pending legal review"},
        )
        assert hold.status_code == 201, hold.text
        held = client.get("/api/companies/tenant-a/document-cleanup/candidates", headers=headers)
        assert "review_on_hold" in held.json()["candidates"][0]["blockers"]

        release = client.post(
            f"/api/companies/tenant-a/document-cleanup/intents/{intent_id}/decisions",
            headers=headers, json={"action": "HOLD_RELEASED", "reason": "Legal review hold was cleared"},
        )
        assert release.status_code == 201, release.text
        retained = client.post(
            f"/api/companies/tenant-a/document-cleanup/intents/{intent_id}/decisions",
            headers=headers, json={"action": "RETAINED", "reason": "Retain the object permanently"},
        )
        assert retained.status_code == 201, retained.text
        after = client.get("/api/companies/tenant-a/document-cleanup/candidates", headers=headers)
        assert "marked_retained" in after.json()["candidates"][0]["blockers"]
        reviews = client.get("/api/companies/tenant-a/document-cleanup/reviews", headers=headers)
        assert reviews.status_code == 200
        assert reviews.json()["reviews"][0]["action"] == "RETAINED"
        assert reviews.json()["automatic_deletion"] is False
        assert EncryptedDocumentStore().exists(created["object_key"])

        with connect() as db:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("DELETE FROM document_cleanup_review_events")
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("DELETE FROM document_retention_policies")


def test_document_metadata_reference_blocks_review_and_manager_cannot_set_policy(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", base64.urlsafe_b64encode(
        b"0123456789abcdef0123456789abcdef").decode("ascii"))
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "encrypted-store"))
    with TestClient(app) as client:
        create_user_membership("retention-senior@example.com", "Senior",
                               "Senior-Strong-Password-2026", "tenant-b", "senior_manager")
        create_user_membership("retention-manager@example.com", "Manager",
                               "Manager-Strong-Password-2026", "tenant-b", "manager")
        senior = _login(client, "retention-senior@example.com", "Senior-Strong-Password-2026")
        manager = _login(client, "retention-manager@example.com", "Manager-Strong-Password-2026")
        denied = _set_policy(client, manager, "tenant-b")
        assert denied.status_code == 403

        created = _create_intent(client, senior, "tenant-b", attach_metadata=True)
        policy = _set_policy(client, senior, "tenant-b", days=1)
        assert policy.status_code == 201, policy.text
        candidates = client.get("/api/companies/tenant-b/document-cleanup/candidates", headers=senior)
        assert candidates.status_code == 200
        record = candidates.json()["candidates"][0]
        assert record["metadata_reference_exists"] is True
        assert "document_metadata_reference_exists" in record["blockers"]
        assert record["eligible_for_human_review"] is False
        blocked = client.post(
            f"/api/companies/tenant-b/document-cleanup/intents/{created['intent']['id']}/open-review",
            headers=senior, json={"reason": "Review this referenced object safely"},
        )
        assert blocked.status_code == 409
        assert EncryptedDocumentStore().exists(created["object_key"])


def test_retention_apis_are_tenant_scoped(monkeypatch, tmp_path):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", base64.urlsafe_b64encode(
        b"0123456789abcdef0123456789abcdef").decode("ascii"))
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "encrypted-store"))
    with TestClient(app) as client:
        create_user_membership("retention-owner@example.com", "Owner",
                               "Owner-Strong-Password-2026", "tenant-c", "senior_manager")
        headers = _login(client, "retention-owner@example.com", "Owner-Strong-Password-2026")
        assert _set_policy(client, headers, "tenant-c").status_code == 201
        denied = client.get("/api/companies/tenant-d/document-retention-policy", headers=headers)
        assert denied.status_code == 403


def test_retention_policy_and_cleanup_review_writes_are_idempotent(monkeypatch, tmp_path):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", base64.urlsafe_b64encode(
        b"0123456789abcdef0123456789abcdef").decode("ascii"))
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "encrypted-store"))
    with TestClient(app) as client:
        create_user_membership(
            "retention-idem@example.com", "Retention Idempotency",
            "Retention-Idempotency-Strong-2026", "tenant-idem", "senior_manager",
        )
        headers = _login(
            client, "retention-idem@example.com", "Retention-Idempotency-Strong-2026"
        )
        created = _create_intent(client, headers, "tenant-idem")
        intent_id = created["intent"]["id"]

        policy_key = "retention-policy-idem-2026-01"
        policy_headers = {**headers, "Idempotency-Key": policy_key}
        policy_payload = {
            "grace_period_days": 1,
            "reason": "Approved retention grace period",
        }
        first_policy = client.post(
            "/api/companies/tenant-idem/document-retention-policy",
            headers=policy_headers, json=policy_payload,
        )
        replay_policy = client.post(
            "/api/companies/tenant-idem/document-retention-policy",
            headers=policy_headers, json=policy_payload,
        )
        assert first_policy.status_code == 201, first_policy.text
        assert replay_policy.status_code == 201, replay_policy.text
        assert replay_policy.headers.get("idempotency-replayed") == "true"
        assert replay_policy.json() == first_policy.json()
        mismatch_policy = client.post(
            "/api/companies/tenant-idem/document-retention-policy",
            headers=policy_headers,
            json={**policy_payload, "grace_period_days": 2},
        )
        assert mismatch_policy.status_code == 409, mismatch_policy.text

        open_url = (
            f"/api/companies/tenant-idem/document-cleanup/intents/{intent_id}/open-review"
        )
        open_key = "retention-review-open-idem-2026"
        open_headers = {**headers, "Idempotency-Key": open_key}
        open_payload = {"reason": "Review the orphaned encrypted object"}
        opened = client.post(open_url, headers=open_headers, json=open_payload)
        assert opened.status_code == 201, opened.text
        replay_open = client.post(open_url, headers=open_headers, json=open_payload)
        assert replay_open.status_code == 201, replay_open.text
        assert replay_open.headers.get("idempotency-replayed") == "true"
        assert replay_open.json() == opened.json()
        mismatch_open = client.post(
            open_url, headers=open_headers,
            json={"reason": "A changed review reason for same key"},
        )
        assert mismatch_open.status_code == 409, mismatch_open.text

        decision_url = (
            f"/api/companies/tenant-idem/document-cleanup/intents/{intent_id}/decisions"
        )
        hold_key = "retention-review-hold-idem-2026"
        hold_headers = {**headers, "Idempotency-Key": hold_key}
        hold_payload = {
            "action": "HOLD_PLACED",
            "reason": "Preserve pending legal review",
        }
        held = client.post(decision_url, headers=hold_headers, json=hold_payload)
        assert held.status_code == 201, held.text
        release = client.post(
            decision_url,
            headers={**headers, "Idempotency-Key": "retention-review-release-2026"},
            json={"action": "HOLD_RELEASED", "reason": "Legal review hold was cleared"},
        )
        assert release.status_code == 201, release.text
        replay_hold = client.post(decision_url, headers=hold_headers, json=hold_payload)
        assert replay_hold.status_code == 201, replay_hold.text
        assert replay_hold.headers.get("idempotency-replayed") == "true"
        assert replay_hold.json() == held.json()
        mismatch_hold = client.post(
            decision_url, headers=hold_headers,
            json={"action": "RETAINED", "reason": "Preserve pending legal review"},
        )
        assert mismatch_hold.status_code == 409, mismatch_hold.text

        reviews = client.get(
            "/api/companies/tenant-idem/document-cleanup/reviews", headers=headers
        )
        assert reviews.status_code == 200, reviews.text
        assert reviews.json()["count"] == 1
        assert reviews.json()["reviews"][0]["action"] == "HOLD_RELEASED"

        with connect() as db:
            policy_count = db.execute(
                "SELECT COUNT(*) AS n FROM document_retention_policies WHERE company_id=?",
                ("tenant-idem",),
            ).fetchone()["n"]
            review_count = db.execute(
                "SELECT COUNT(*) AS n FROM document_cleanup_review_events WHERE company_id=? AND intent_id=?",
                ("tenant-idem", intent_id),
            ).fetchone()["n"]
            policy_audits = db.execute(
                "SELECT COUNT(*) AS n FROM audit_events WHERE company_id=? AND action=?",
                ("tenant-idem", "document.retention_policy_created"),
            ).fetchone()["n"]
            review_audits = db.execute(
                "SELECT COUNT(*) AS n FROM audit_events WHERE company_id=? AND action IN (?,?)",
                ("tenant-idem", "document.cleanup_review_opened",
                 "document.cleanup_review_decision_recorded"),
            ).fetchone()["n"]
        assert policy_count == 1
        assert review_count == 3  # OPENED, HOLD_PLACED and HOLD_RELEASED only; the late replay adds none.
        assert policy_audits == 1
        assert review_audits == 3


def _raise_retention_audit_outage(*args, **kwargs):
    raise OSError("simulated retention audit store outage")


def test_retention_policy_creation_rolls_back_when_audit_fails(monkeypatch):
    company = "retention-audit-outage"
    email = "retention-audit-admin@example.com"
    password = "Retention-Audit-Password-2026"
    with TestClient(app, raise_server_exceptions=False) as client:
        create_user_membership(email, "Retention Audit Admin", password, company, "senior_manager")
        headers = _login(client, email, password)
        headers["Idempotency-Key"] = "retention-policy-audit-failure-001"
        monkeypatch.setattr("app.audit.write_audit", _raise_retention_audit_outage)
        response = client.post(
            f"/api/companies/{company}/document-retention-policy",
            headers=headers,
            json={"grace_period_days": 2, "reason": "آزمون بازگشت ثبت سیاست نگهداری"},
        )
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated retention audit store outage" not in response.text
        with connect() as db:
            policies = db.execute(
                "SELECT COUNT(*) AS n FROM document_retention_policies WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='document_retention_policy'
                     AND action='document.retention_policy_created'""",
                (company,),
            ).fetchone()["n"]
            idempotency = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='documents.retention_policy.create'
                     AND idempotency_key=?""",
                (company, "retention-policy-audit-failure-001"),
            ).fetchone()["n"]
        assert policies == 0
        assert audits == 0
        assert idempotency == 0

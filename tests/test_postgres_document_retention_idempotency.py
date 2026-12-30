"""PostgreSQL 16 concurrency coverage for document-retention retries."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
import hashlib
import os
import uuid

import pytest
psycopg = pytest.importorskip("psycopg", reason="PostgreSQL integration tests require psycopg.")
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.documents import EncryptedDocumentStore
from app.database import is_postgres
from app.main import app


pytestmark = pytest.mark.skipif(
    not is_postgres(), reason="PostgreSQL integration tests require DATABASE_URL."
)


def test_postgres_document_retention_policy_and_review_are_idempotent_under_concurrency(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "encrypted-store"))
    company = "pg-retention-idem-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:8]
    email = f"retention-idem-{suffix}@example.com"
    password = "Postgres-Retention-Idempotency-2026!"

    with TestClient(app) as client:
        create_user_membership(
            email, "Postgres Retention Idempotency", password,
            company, "senior_manager",
        )
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "PG-RETENTION-" + suffix,
            "title": "پرونده آزمون نگهداری اسناد",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]

        plaintext = b"%PDF-1.7\nPostgreSQL retention idempotency test\n%%EOF"
        document_id = uuid.uuid4().hex
        object_key = f"{document_id[:2]}/{document_id}.enc"
        digest = hashlib.sha256(plaintext).hexdigest()
        fingerprint = hashlib.sha256(
            f"{company}:{contract_id}:{document_id}:{digest}".encode()
        ).hexdigest()
        intent_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            admin.execute(
                """INSERT INTO public.document_write_intents(
                       id,company_id,contract_id,version_number,document_id,object_key,
                       operation_kind,idempotency_key,request_fingerprint,plaintext_sha256,
                       size_bytes,media_type,original_filename,created_by,state,
                       last_error_code,next_attempt_at,created_at,updated_at
                   ) VALUES(%s,%s,%s,1,%s,%s,'upload',%s,%s,%s,%s,'application/pdf',
                            'orphaned.pdf',%s,'CLEANUP_PENDING',%s,%s,%s,%s)""",
                (
                    intent_id, company, contract_id, document_id, object_key,
                    "pg-retention-intent-" + suffix, fingerprint, digest, len(plaintext),
                    email, "test_orphaned_pending_review", now,
                    now - timedelta(days=3), now - timedelta(days=3),
                ),
            )

        EncryptedDocumentStore().write(
            object_key=object_key, company_id=company, contract_id=contract_id,
            version_number=1, document_id=document_id, plaintext=plaintext,
        )

        policy_url = f"/api/companies/{company}/document-retention-policy"
        policy_headers = {
            **headers, "Idempotency-Key": "pg-retention-policy-" + suffix,
        }
        policy_payload = {
            "grace_period_days": 1,
            "reason": "Approved retention grace period for orphan objects",
        }
        policy_barrier = Barrier(2)

        def set_policy():
            policy_barrier.wait(timeout=10)
            return client.post(policy_url, headers=policy_headers, json=policy_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(set_policy), executor.submit(set_policy)]
            policy_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in policy_responses] == [201, 201], [
            (response.status_code, response.text) for response in policy_responses
        ]
        assert policy_responses[0].json() == policy_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in policy_responses
        ) == 1

        open_url = (
            f"/api/companies/{company}/document-cleanup/intents/{intent_id}/open-review"
        )
        open_headers = {
            **headers, "Idempotency-Key": "pg-retention-open-" + suffix,
        }
        open_payload = {"reason": "Review the orphaned encrypted document object"}
        open_barrier = Barrier(2)

        def open_review():
            open_barrier.wait(timeout=10)
            return client.post(open_url, headers=open_headers, json=open_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(open_review), executor.submit(open_review)]
            open_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in open_responses] == [201, 201], [
            (response.status_code, response.text) for response in open_responses
        ]
        assert open_responses[0].json() == open_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in open_responses
        ) == 1

        decision_url = (
            f"/api/companies/{company}/document-cleanup/intents/{intent_id}/decisions"
        )
        hold_headers = {
            **headers, "Idempotency-Key": "pg-retention-hold-" + suffix,
        }
        hold_payload = {
            "action": "HOLD_PLACED", "reason": "Preserve pending legal review",
        }
        decision_barrier = Barrier(2)

        def place_hold():
            decision_barrier.wait(timeout=10)
            return client.post(decision_url, headers=hold_headers, json=hold_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(place_hold), executor.submit(place_hold)]
            decision_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in decision_responses] == [201, 201], [
            (response.status_code, response.text) for response in decision_responses
        ]
        assert decision_responses[0].json() == decision_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in decision_responses
        ) == 1

        release = client.post(
            decision_url,
            headers={**headers, "Idempotency-Key": "pg-retention-release-" + suffix},
            json={"action": "HOLD_RELEASED", "reason": "Legal review hold was cleared"},
        )
        assert release.status_code == 201, release.text
        late_replay = client.post(decision_url, headers=hold_headers, json=hold_payload)
        assert late_replay.status_code == 201, late_replay.text
        assert late_replay.headers.get("idempotency-replayed") == "true"
        assert late_replay.json() == decision_responses[0].json()

        mismatch = client.post(
            decision_url, headers=hold_headers,
            json={"action": "RETAINED", "reason": "Preserve pending legal review"},
        )
        assert mismatch.status_code == 409, mismatch.text

        audit = client.get(f"/api/audit?company_id={company}&limit=100", headers=headers)
        assert audit.status_code == 200, audit.text
        actions = [event["action"] for event in audit.json()]
        assert actions.count("document.retention_policy_created") == 1
        assert actions.count("document.cleanup_review_opened") == 1
        assert actions.count("document.cleanup_review_decision_recorded") == 2

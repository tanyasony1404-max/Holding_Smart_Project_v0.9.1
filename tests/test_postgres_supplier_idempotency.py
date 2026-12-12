"""Focused PostgreSQL concurrency test for supplier creation idempotency."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import is_postgres
from app.main import app


pytestmark = pytest.mark.skipif(
    not is_postgres(),
    reason="PostgreSQL integration tests require DATABASE_URL.",
)


def test_postgres_supplier_create_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-supplier-idem-" + suffix
    email = "supplier-idem-" + suffix + "@example.com"
    password = "Supplier-Create-Idempotency-2026!"

    with TestClient(app) as client:
        create_user_membership(
            email, "Supplier Create Idempotency", password, company, "manager"
        )
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        auth_headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        payload = {
            "company_id": company,
            "supplier_code": "SUP-" + suffix,
            "name": "تأمین‌کننده آزمون هم‌زمانی ایجاد",
            "contact_name": "واحد فروش",
            "email": "sales-" + suffix + "@example.com",
            "phone": "02100000000",
        }
        request_headers = {
            **auth_headers,
            "Idempotency-Key": "pg-supplier-create-" + uuid.uuid4().hex,
        }
        barrier = Barrier(2)

        def create_supplier_request():
            barrier.wait(timeout=10)
            return client.post(
                "/api/commercial/suppliers", headers=request_headers, json=payload
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_supplier_request) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        mismatch = client.post(
            "/api/commercial/suppliers",
            headers=request_headers,
            json={**payload, "name": "نام متفاوت"},
        )
        assert mismatch.status_code == 409, mismatch.text

        updated = client.patch(
            f"/api/commercial/suppliers/{responses[0].json()['id']}",
            headers=auth_headers,
            json={"company_id": company, "status": "inactive"},
        )
        assert updated.status_code == 200, updated.text
        replay_after_change = client.post(
            "/api/commercial/suppliers", headers=request_headers, json=payload
        )
        assert replay_after_change.status_code == 201, replay_after_change.text
        assert replay_after_change.headers.get("idempotency-replayed") == "true"
        assert replay_after_change.json() == responses[0].json()

        audit = client.get(f"/api/audit?company_id={company}&limit=100", headers=auth_headers)
        assert audit.status_code == 200, audit.text
        creation_events = [
            event for event in audit.json()
            if event["action"] == "supplier.created"
            and event["entity_id"] == str(responses[0].json()["id"])
        ]
        assert len(creation_events) == 1

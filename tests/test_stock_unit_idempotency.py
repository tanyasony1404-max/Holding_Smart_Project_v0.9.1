"""Regression tests for idempotent stock-unit creation in the commercial API."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import DB_PATH, connect, is_postgres
from app.main import app


def setup_function():
    # Mirror the existing isolated SQLite test convention used by test_commercial.py.
    if not is_postgres() and DB_PATH.exists():
        DB_PATH.unlink()


def test_stock_unit_create_replays_original_response_and_rejects_key_reuse():
    if is_postgres():
        pytest.skip("SQLite-specific test; PostgreSQL concurrency is covered below")

    with TestClient(app) as client:
        payload = {
            "company_id": " co-stock-unit-idem ",
            "code": " pcs ",
            "name": " عدد ",
            "dimension": "count",
        }
        headers = {"Idempotency-Key": "stock-unit-create-idem-2026"}

        created = client.post(
            "/api/commercial/stock-units", headers=headers, json=payload
        )
        assert created.status_code == 201, created.text
        assert created.json()["company_id"] == "co-stock-unit-idem"
        assert created.json()["code"] == "PCS"
        assert created.json()["name"] == "عدد"

        replayed = client.post(
            "/api/commercial/stock-units",
            headers=headers,
            json={
                "company_id": "co-stock-unit-idem",
                "code": "PCS",
                "name": "عدد",
                "dimension": "count",
            },
        )
        assert replayed.status_code == 201, replayed.text
        assert replayed.headers.get("idempotency-replayed") == "true"
        assert replayed.json() == created.json()

        mismatch = client.post(
            "/api/commercial/stock-units",
            headers=headers,
            json={**payload, "name": "واحد متفاوت"},
        )
        assert mismatch.status_code == 409, mismatch.text

        with connect() as db:
            unit_count = db.execute(
                "SELECT COUNT(*) AS total FROM stock_units WHERE company_id=?",
                ("co-stock-unit-idem",),
            ).fetchone()["total"]
            audit_count = db.execute(
                """SELECT COUNT(*) AS total FROM audit_events
                   WHERE company_id=? AND entity_type='stock_unit'
                     AND action='stock_unit.created'""",
                ("co-stock-unit-idem",),
            ).fetchone()["total"]
        assert unit_count == 1
        assert audit_count == 1


@pytest.mark.skipif(
    not is_postgres(),
    reason="PostgreSQL concurrency test requires DATABASE_URL and the CI integration service",
)
def test_postgres_stock_unit_create_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-stock-unit-idem-" + suffix
    email = "stock-unit-idem-" + suffix + "@example.com"
    password = "Stock-Unit-Idempotency-2026!"

    with TestClient(app) as client:
        create_user_membership(
            email, "Stock Unit Idempotency", password, company, "manager"
        )
        login = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        assert login.status_code == 200, login.text
        auth_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        request_headers = {
            **auth_headers,
            "Idempotency-Key": "pg-stock-unit-create-" + uuid.uuid4().hex,
        }
        payload = {
            "company_id": company,
            "code": "PCS",
            "name": "عدد",
            "dimension": "count",
        }
        barrier = Barrier(2)

        def create_request():
            barrier.wait(timeout=10)
            return client.post(
                "/api/commercial/stock-units", headers=request_headers, json=payload
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_request) for _ in range(2)]
            responses = [future.result(timeout=45) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        mismatch = client.post(
            "/api/commercial/stock-units",
            headers=request_headers,
            json={**payload, "name": "نام متفاوت"},
        )
        assert mismatch.status_code == 409, mismatch.text

        listed = client.get(
            f"/api/commercial/stock-units?company_id={company}",
            headers=auth_headers,
        )
        assert listed.status_code == 200, listed.text
        assert len(listed.json()) == 1
        assert listed.json()[0]["code"] == "PCS"

        audit = client.get(
            f"/api/audit?company_id={company}&limit=100",
            headers=auth_headers,
        )
        assert audit.status_code == 200, audit.text
        creation_events = [
            event for event in audit.json()
            if event["action"] == "stock_unit.created"
        ]
        assert len(creation_events) == 1

def test_stock_unit_create_rejects_malformed_idempotency_key():
    if is_postgres():
        pytest.skip("SQLite-specific input validation test")
    with TestClient(app) as client:
        response = client.post(
            "/api/commercial/stock-units",
            headers={"Idempotency-Key": "invalid key with spaces"},
            json={
                "company_id": "co-stock-unit-invalid-key",
                "code": "PCS",
                "name": "عدد",
                "dimension": "count",
            },
        )
        assert response.status_code == 422, response.text

"""PostgreSQL concurrency coverage for inventory catalog idempotency."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import uuid

import pytest
psycopg = pytest.importorskip("psycopg", reason="PostgreSQL integration tests require psycopg.")
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import is_postgres
from app.main import app


pytestmark = pytest.mark.skipif(
    not is_postgres(), reason="PostgreSQL integration tests require DATABASE_URL."
)


def test_postgres_inventory_catalog_writes_replay_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-inventory-idem-" + suffix
    email = "inventory-idem-" + suffix + "@example.com"
    password = "Inventory-Catalog-Idempotency-2026!"

    with TestClient(app) as client:
        create_user_membership(email, "Inventory Idempotency", password, company, "manager")
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        auth = {"Authorization": "Bearer " + login.json()["access_token"]}

        base = client.post("/api/commercial/stock-units", headers=auth, json={
            "company_id": company, "code": "PCS", "name": "عدد", "dimension": "count",
        })
        assert base.status_code == 201, base.text
        item_payload = {
            "company_id": company, "sku": "PG-IDEM-" + suffix,
            "name": "کالای آزمون هم‌زمانی PostgreSQL", "base_unit_id": base.json()["id"],
        }
        key_headers = {**auth, "Idempotency-Key": "pg-inventory-create-" + uuid.uuid4().hex}
        barrier = Barrier(2)

        def create_item():
            barrier.wait(timeout=10)
            return client.post("/api/commercial/stock-items", headers=key_headers, json=item_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_item), executor.submit(create_item)]
            responses = [future.result(timeout=30) for future in futures]
        assert [response.status_code for response in responses] == [201, 201], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(response.headers.get("idempotency-replayed") == "true" for response in responses) == 1
        item_id = responses[0].json()["id"]

        warehouse_payload = {
            "company_id": company, "warehouse_code": "MAIN-" + suffix[:6],
            "name": "انبار آزمون هم‌زمانی", "is_default": True,
        }
        warehouse_headers = {**auth, "Idempotency-Key": "pg-warehouse-create-" + uuid.uuid4().hex}
        barrier = Barrier(2)

        def create_warehouse():
            barrier.wait(timeout=10)
            return client.post("/api/commercial/warehouses", headers=warehouse_headers, json=warehouse_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_warehouse), executor.submit(create_warehouse)]
            warehouses = [future.result(timeout=30) for future in futures]
        assert [response.status_code for response in warehouses] == [201, 201], [
            response.text for response in warehouses
        ]
        assert warehouses[0].json() == warehouses[1].json()
        assert sum(response.headers.get("idempotency-replayed") == "true" for response in warehouses) == 1

        audit = client.get(f"/api/audit?company_id={company}&limit=100", headers=auth)
        assert audit.status_code == 200, audit.text
        events = audit.json()
        item_events = [event for event in events if event["action"] == "stock_item.created" and event["entity_id"] == str(item_id)]
        warehouse_events = [event for event in events if event["action"] == "warehouse.created" and event["entity_id"] == str(warehouses[0].json()["id"])]
        assert len(item_events) == 1
        assert len(warehouse_events) == 1

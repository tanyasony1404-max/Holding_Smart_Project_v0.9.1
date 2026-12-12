"""Focused PostgreSQL concurrency regressions for commercial write idempotency."""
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


def test_postgres_purchase_order_item_add_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-po-item-idem-" + suffix
    email = "po-item-idem-" + suffix + "@example.com"
    password = "Purchase-Order-Item-Idempotency-2026!"

    with TestClient(app) as client:
        create_user_membership(
            email, "Purchase Order Item Idempotency", password, company, "manager"
        )
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        supplier = client.post("/api/commercial/suppliers", headers=headers, json={
            "company_id": company,
            "supplier_code": "SUP-" + suffix,
            "name": "تأمین‌کننده آزمون هم‌زمانی اقلام سفارش",
        })
        assert supplier.status_code == 201, supplier.text
        rfq = client.post("/api/commercial/rfqs", headers=headers, json={
            "company_id": company,
            "rfq_number": "RFQ-" + suffix,
            "title": "آزمون ثبت تکرارناپذیر قلم سفارش خرید",
            "supplier_ids": [supplier.json()["id"]],
        })
        assert rfq.status_code == 201, rfq.text
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id={company}",
            headers=headers,
            json={
                "supplier_id": supplier.json()["id"],
                "amount_minor": 3000,
                "currency": "IRR",
                "delivery_days": 2,
            },
        )
        assert quotation.status_code == 201, quotation.text
        order = client.post("/api/commercial/purchase-orders", headers=headers, json={
            "company_id": company,
            "po_number": "PO-" + suffix,
            "quotation_id": quotation.json()["id"],
        })
        assert order.status_code == 201, order.text

        order_id = order.json()["id"]
        item_url = f"/api/commercial/purchase-orders/{order_id}/items"
        item_payload = {
            "company_id": company,
            "item_number": "1",
            "description": "قلم تکرارناپذیر آزمون PostgreSQL",
            "quantity_milli": 1000,
            "unit": "عدد",
            "unit_price_minor": 3000,
        }
        request_headers = {
            **headers,
            "Idempotency-Key": "pg-po-item-add-" + uuid.uuid4().hex,
        }
        barrier = Barrier(2)

        def add_item():
            barrier.wait(timeout=10)
            return client.post(item_url, headers=request_headers, json=item_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(add_item), executor.submit(add_item)]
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
            item_url,
            headers=request_headers,
            json={**item_payload, "quantity_milli": 2000},
        )
        assert mismatch.status_code == 409, mismatch.text

        register = client.get(
            f"/api/commercial/purchase-orders/{order_id}/items?company_id={company}",
            headers=headers,
        )
        assert register.status_code == 200, register.text
        assert len(register.json()["items"]) == 1
        assert register.json()["items_total_minor"] == 3000

        audit = client.get(f"/api/audit?company_id={company}&limit=100", headers=headers)
        assert audit.status_code == 200, audit.text
        item_events = [
            event for event in audit.json()
            if event["action"] == "purchase_order.item_added"
            and event["entity_type"] == "purchase_order_item"
            and event["entity_id"] == str(responses[0].json()["id"])
        ]
        assert len(item_events) == 1

        issued = client.post(
            f"/api/commercial/purchase-orders/{order_id}/issue?company_id={company}",
            headers=headers,
        )
        assert issued.status_code == 200, issued.text

        # The original successful action must still replay after the order state changes.
        replay_after_issue = client.post(item_url, headers=request_headers, json=item_payload)
        assert replay_after_issue.status_code == 201, replay_after_issue.text
        assert replay_after_issue.json() == responses[0].json()
        assert replay_after_issue.headers.get("idempotency-replayed") == "true"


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

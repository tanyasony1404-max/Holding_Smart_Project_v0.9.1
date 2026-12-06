"""PostgreSQL-backed end-to-end smoke test (runs only in the PostgreSQL CI job)."""
from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import connect, is_postgres
from app.main import app
from migrations.runner import upgrade_database


pytestmark = pytest.mark.skipif(
    not is_postgres(),
    reason="PostgreSQL integration tests require DATABASE_URL.",
)


def test_postgres_migrations_and_contract_commercial_audit_flow(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-ci-" + uuid.uuid4().hex[:12]
    email = "manager-" + uuid.uuid4().hex[:10] + "@example.com"
    password = "Postgres-Integration-Password-2026"

    with TestClient(app) as client:
        # Startup applies the initial schema migration. A second run must be a no-op.
        assert upgrade_database(os.environ["DATABASE_URL"]) == []
        with connect() as db:
            versions = db.execute(
                "SELECT version,checksum_sha256 FROM schema_migrations ORDER BY version"
            ).fetchall()
            assert len(versions) == 1
            assert versions[0]["version"] == "001_initial_schema.sql"

        create_user_membership(email, "PostgreSQL CI Manager", password, company, "manager")
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "PG-CONTRACT-001",
            "title": "PostgreSQL Integration Contract",
        })
        assert contract.status_code == 201
        contract_id = contract.json()["id"]

        supplier = client.post("/api/commercial/suppliers", headers=headers, json={
            "company_id": company,
            "supplier_code": "PG-SUP-001",
            "name": "PostgreSQL Integration Supplier",
        })
        assert supplier.status_code == 201
        supplier_id = supplier.json()["id"]

        rfq = client.post("/api/commercial/rfqs", headers=headers, json={
            "company_id": company,
            "rfq_number": "PG-RFQ-001",
            "title": "PostgreSQL Integration RFQ",
            "supplier_ids": [supplier_id],
        })
        assert rfq.status_code == 201

        quotation = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations",
            headers=headers,
            json={
                "supplier_id": supplier_id,
                "amount_minor": 125000,
                "currency": "IRR",
                "delivery_days": 5,
                "notes": "CI quotation",
            },
        )
        assert quotation.status_code == 201

        purchase_order = client.post("/api/commercial/purchase-orders", headers=headers, json={
            "company_id": company,
            "po_number": "PG-PO-001",
            "quotation_id": quotation.json()["id"],
        })
        assert purchase_order.status_code == 201
        order_id = purchase_order.json()["id"]

        issued = client.post(
            f"/api/commercial/purchase-orders/{order_id}/issue?company_id={company}",
            headers=headers,
        )
        assert issued.status_code == 200

        receipt = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts",
            headers=headers,
            json={
                "company_id": company,
                "receipt_number": "PG-GRN-001",
                "amount_minor": 125000,
                "notes": "Full delivery",
            },
        )
        assert receipt.status_code == 201
        assert receipt.json()["order_status"] == "received"

        returned = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt.json()['receipt']['id']}/returns",
            headers=headers,
            json={
                "company_id": company,
                "return_number": "PG-RET-001",
                "amount_minor": 5000,
                "reason": "Damaged item",
            },
        )
        assert returned.status_code == 201
        assert returned.json()["remaining_returnable_minor"] == 120000

        audit = client.get("/api/audit?company_id=" + company, headers=headers)
        assert audit.status_code == 200
        actions = {event["action"] for event in audit.json()}
        assert {
            "contract.created",
            "supplier.created",
            "rfq.created",
            "quotation.submitted",
            "purchase_order.created",
            "purchase_order.issued",
            "purchase_order.receipt_recorded",
            "purchase_order.return_recorded",
        }.issubset(actions)
        assert all(event["actor_id"] == email for event in audit.json())

        # Database trigger must reject UPDATE even when a caller bypasses the API.
        event_id = audit.json()[0]["id"]
        with pytest.raises(Exception, match="audit events are append-only"):
            with connect() as db:
                db.execute(
                    "UPDATE audit_events SET action=? WHERE id=?",
                    ("tampered", event_id),
                )

        # A tenant cannot read another tenant's audit feed.
        assert client.get(
            "/api/audit?company_id=unrelated-company", headers=headers
        ).status_code == 403

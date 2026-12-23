"""PostgreSQL coverage for version-pinned contract metadata snapshots."""
from __future__ import annotations

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import is_postgres
from app.main import app

pytestmark = pytest.mark.skipif(
    not is_postgres(), reason="PostgreSQL integration tests require DATABASE_URL."
)


def _login(client, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_postgres_contract_metadata_snapshot_survives_create_version_and_draft_edit(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-metadata-snapshot-" + suffix
    email = "metadata-snapshot-" + suffix + "@example.com"
    password = "Metadata-Snapshot-2026-Strong!"
    create_user_membership(email, "Metadata Snapshot Manager", password, company, "manager")

    with TestClient(app) as client:
        headers = _login(client, email, password)
        created = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "META-" + suffix,
            "title": "قرارداد نسخه اول",
            "contract_type": "service",
            "counterparty_name": "شرکت اولیه",
            "counterparty_registration_no": "REG-001",
            "responsible_person": "مسئول اولیه",
            "amount_minor": 125000,
            "currency": "IRR",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "notes": "یادداشت نسخه اول",
        })
        assert created.status_code == 201, created.text
        contract = created.json()
        contract_id = contract["id"]

        def versions():
            response = client.get(
                f"/api/contracts/{contract_id}/versions?company_id={company}",
                headers=headers,
            )
            assert response.status_code == 200, response.text
            return {row["version_number"]: json.loads(row["metadata_snapshot_json"])
                    for row in response.json()}

        snapshot1 = versions()[1]
        assert snapshot1["counterparty_name"] == "شرکت اولیه"
        assert snapshot1["currency"] == "IRR"

        body = client.post(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            headers={**headers, "Idempotency-Key": "pg-metadata-version-" + suffix},
            json={"title": "نسخه متنی دوم", "body": "متن حقوقی نسخه دوم", "created_by": "ignored"},
        )
        assert body.status_code == 201, body.text
        snapshot2 = versions()[2]
        assert snapshot2 == snapshot1

        updated = client.patch(
            f"/api/contracts/{contract_id}/metadata",
            headers={**headers, "Idempotency-Key": "pg-metadata-edit-" + suffix},
            json={
                "company_id": company,
                "contract_number": "META-" + suffix,
                "title": "قرارداد نسخه سوم",
                "contract_type": "goods_purchase",
                "counterparty_name": "شرکت اصلاح‌شده",
                "counterparty_registration_no": "REG-002",
                "responsible_person": "مسئول جدید",
                "amount_minor": 250000,
                "currency": "usd",
                "start_date": "2026-02-01",
                "end_date": "2027-01-31",
                "notes": "یادداشت نسخه سوم",
                "expected_current_version": 2,
            },
        )
        assert updated.status_code == 200, updated.text
        snapshots = versions()
        assert snapshots[1] == snapshot1
        assert snapshots[2] == snapshot1
        assert snapshots[3]["contract_type"] == "goods_purchase"
        assert snapshots[3]["counterparty_name"] == "شرکت اصلاح‌شده"
        assert snapshots[3]["currency"] == "USD"
        assert snapshots[3]["notes"] == "یادداشت نسخه سوم"

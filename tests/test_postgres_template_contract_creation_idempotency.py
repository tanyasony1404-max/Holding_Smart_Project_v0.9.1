"""PostgreSQL 16 concurrency coverage for template-based contract creation."""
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


def _login(client, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_postgres_template_contract_creation_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-template-contract-idem-" + suffix
    password = "Template-Contract-Idempotency-2026!"
    creator_email = "template-creator-" + suffix + "@example.com"
    approver_email = "template-approver-" + suffix + "@example.com"
    publisher_email = "template-publisher-" + suffix + "@example.com"

    create_user_membership(creator_email, "Template Creator", password, company, "manager")
    create_user_membership(approver_email, "Template Approver", password, company, "manager")
    create_user_membership(publisher_email, "Template Publisher", password, company, "senior_manager")

    with TestClient(app) as client:
        creator_headers = _login(client, creator_email, password)
        approver_headers = _login(client, approver_email, password)
        publisher_headers = _login(client, publisher_email, password)

        template = client.post(
            "/api/templates",
            headers=creator_headers,
            json={
                "company_id": company,
                "code": "PG-TEMPLATE-IDEM",
                "name": "الگوی آزمون هم‌زمانی PostgreSQL",
                "body": "متن نسخه منتشرشده",
                "category": "خدمات",
                "scope": "company",
            },
        )
        assert template.status_code == 201, template.text
        template_id = template.json()["id"]

        submitted = client.post(
            f"/api/templates/{template_id}/submit?company_id={company}",
            headers=creator_headers,
        )
        assert submitted.status_code == 200, submitted.text

        approved = client.post(
            f"/api/templates/{template_id}/approve?company_id={company}",
            headers=approver_headers,
        )
        assert approved.status_code == 200, approved.text

        published = client.post(
            f"/api/templates/{template_id}/publish?company_id={company}",
            headers=publisher_headers,
        )
        assert published.status_code == 200, published.text

        payload = {
            "company_id": company,
            "contract_number": "PG-TEMPLATE-IDEM-" + suffix,
            "title": "قرارداد ایجادشده از الگو",
            "created_by": "untrusted-dashboard-value",
            "contract_type": "service",
            "counterparty_name": "شرکت آزمون",
            "amount_minor": 50000,
            "currency": "IRR",
        }
        idempotency_key = "pg-template-contract-" + uuid.uuid4().hex
        request_headers = {**creator_headers, "Idempotency-Key": idempotency_key}
        url = f"/api/templates/{template_id}/contracts"
        barrier = Barrier(2)

        def create():
            barrier.wait(timeout=10)
            return client.post(url, headers=request_headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create) for _ in range(2)]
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
            url,
            headers=request_headers,
            json={**payload, "title": "عنوان متفاوت"},
        )
        assert mismatch.status_code == 409, mismatch.text

        contract_id = responses[0].json()["id"]
        versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            headers=creator_headers,
        )
        assert versions.status_code == 200, versions.text
        assert [row["version_number"] for row in versions.json()] == [1]

        audit = client.get(
            f"/api/audit?company_id={company}&limit=100",
            headers=creator_headers,
        )
        assert audit.status_code == 200, audit.text
        creation_events = [
            event for event in audit.json()
            if event["action"] == "contract.created_from_template"
            and event["entity_id"] == str(contract_id)
        ]
        assert len(creation_events) == 1

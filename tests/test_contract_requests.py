import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import DB_PATH
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def request_payload(**overrides):
    payload = {
        "company_id": "request-company",
        "department": "معاونت فناوری",
        "requester_name": "کارشناس درخواست",
        "contract_type": "service",
        "subject": "خدمات پشتیبانی سامانه",
        "justification": "تداوم خدمت و رفع نیاز عملیاتی",
        "proposed_counterparty_name": "شرکت خدماتی نمونه",
        "budget_reference": "BUD-1405-07",
        "amount_minor": 2500000,
        "currency": "irr",
        "needed_by": "2027-01-15",
        "priority": "high",
        "conflict_of_interest": "not_declared",
    }
    payload.update(overrides)
    return payload


def test_request_creation_tracking_search_and_tenant_scope():
    with TestClient(app) as client:
        created = client.post("/api/contract-requests", json=request_payload())
        assert created.status_code == 201
        row = created.json()
        assert row["request_number"].startswith("CR-")
        assert row["status"] == "submitted"
        assert row["currency"] == "IRR"
        assert row["needed_by"] == "2027-01-15"
        assert row["amount_minor"] == 2500000
        assert row["created_by"] == "anonymous-development"

        second = client.post(
            "/api/contract-requests",
            json=request_payload(
                company_id="request-company",
                subject="خرید تجهیزات",
                contract_type="goods_purchase",
                priority="urgent",
            ),
        )
        assert second.status_code == 201

        filtered = client.get(
            "/api/contract-requests?company_id=request-company&status=submitted&contract_type=service"
        )
        assert filtered.status_code == 200
        assert [item["id"] for item in filtered.json()] == [row["id"]]

        searched = client.get(
            "/api/contract-requests?company_id=request-company&q=%D8%B3%D8%A7%D9%85%D8%A7%D9%86%D9%87"
        )
        assert searched.status_code == 200
        assert [item["id"] for item in searched.json()] == [row["id"]]

        other_tenant = client.get(
            "/api/contract-requests?company_id=other-company"
        )
        assert other_tenant.status_code == 200
        assert other_tenant.json() == []


def test_request_review_requires_order_and_rejection_reason():
    with TestClient(app) as client:
        row = client.post(
            "/api/contract-requests", json=request_payload()
        ).json()
        request_id = row["id"]

        direct_decision = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id=request-company",
            json={"decision": "approved", "comment": "باید رد شود"},
        )
        assert direct_decision.status_code == 409

        started = client.post(
            f"/api/contract-requests/{request_id}/start-review?company_id=request-company"
        )
        assert started.status_code == 200
        assert started.json()["status"] == "under_review"

        missing_rejection_reason = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id=request-company",
            json={"decision": "rejected", "comment": "   "},
        )
        assert missing_rejection_reason.status_code == 422

        rejected = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id=request-company",
            json={"decision": "rejected", "comment": "بودجه یا مستند پشتیبان ارائه نشده است"},
        )
        assert rejected.status_code == 200
        assert rejected.json()["status"] == "rejected"
        assert rejected.json()["decision_comment"] == "بودجه یا مستند پشتیبان ارائه نشده است"

        repeated = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id=request-company",
            json={"decision": "approved", "comment": "تغییر تصمیم"},
        )
        assert repeated.status_code == 409


def test_request_validation_rejects_invalid_amount_currency_and_conflict_declaration():
    with TestClient(app) as client:
        assert client.post(
            "/api/contract-requests",
            json=request_payload(amount_minor=-1),
        ).status_code == 422
        assert client.post(
            "/api/contract-requests",
            json=request_payload(currency="RIAL"),
        ).status_code == 422
        assert client.post(
            "/api/contract-requests",
            json=request_payload(conflict_of_interest="declared", conflict_details=""),
        ).status_code == 422
        for field in ("requester_name", "subject", "justification"):
            assert client.post(
                "/api/contract-requests",
                json=request_payload(**{field: "   "}),
            ).status_code == 422


def test_request_review_requires_manager_role(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    email = "request-specialist@example.com"
    password = "Request-Role-Test-Password-2026"
    with TestClient(app) as client:
        create_user_membership(
            email, "Contract Request Specialist", password,
            "request-company", "specialist"
        )
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        created = client.post(
            "/api/contract-requests",
            headers=headers,
            json=request_payload(),
        )
        assert created.status_code == 201
        denied = client.post(
            f"/api/contract-requests/{created.json()['id']}/start-review?company_id=request-company",
            headers=headers,
        )
        assert denied.status_code == 403

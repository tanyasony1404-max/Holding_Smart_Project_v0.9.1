from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import DB_PATH, connect
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def login(client, email, password):
    response = client.post("/api/auth/login", json={
        "email": email,
        "password": password,
    })
    assert response.status_code == 200
    return response.json()["access_token"]


def test_company_audit_is_visible_to_managers_only(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "audit-manager@example.com", "Audit Manager", "Audit-Manager-Strong-2026",
            "company-audit", "manager"
        )
        create_user_membership(
            "audit-reader@example.com", "Audit Reader", "Audit-Reader-Strong-2026",
            "company-audit", "user"
        )
        manager_token = login(
            client, "audit-manager@example.com", "Audit-Manager-Strong-2026"
        )
        reader_token = login(
            client, "audit-reader@example.com", "Audit-Reader-Strong-2026"
        )
        manager_headers = {"Authorization": f"Bearer {manager_token}"}
        reader_headers = {"Authorization": f"Bearer {reader_token}"}

        contract = client.post("/api/contracts", headers=manager_headers, json={
            "company_id": "company-audit",
            "contract_number": "AUD-001",
            "title": "قرارداد ممیزی"
        })
        assert contract.status_code == 201

        supplier = client.post("/api/commercial/suppliers", headers=manager_headers, json={
            "company_id": "company-audit",
            "supplier_code": "AUD-SUP-1",
            "name": "تأمین‌کننده ممیزی"
        })
        assert supplier.status_code == 201

        audit = client.get(
            "/api/audit?company_id=company-audit&limit=20",
            headers=manager_headers,
        )
        assert audit.status_code == 200
        actions = [item["action"] for item in audit.json()]
        assert "contract.created" in actions
        assert "supplier.created" in actions
        assert all(item["actor_id"] == "audit-manager@example.com" for item in audit.json())
        with connect() as db:
            trigger_names = {
                row["name"] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger'"
                ).fetchall()
            }
        assert "prevent_audit_event_update" in trigger_names
        assert "prevent_audit_event_delete" in trigger_names

        denied = client.get(
            "/api/audit?company_id=company-audit",
            headers=reader_headers,
        )
        assert denied.status_code == 403

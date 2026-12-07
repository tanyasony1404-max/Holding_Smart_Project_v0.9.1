"""Regression tests for audit-chain timestamp coverage."""
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import DB_PATH, connect
from app.main import app


def test_audit_hash_chain_detects_timestamp_tampering(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "company-audit-timestamp"
    password = "Audit-Timestamp-Manager-Strong-2026"
    if DB_PATH.exists():
        DB_PATH.unlink()

    with TestClient(app) as client:
        create_user_membership(
            "audit-timestamp-manager@example.com",
            "Audit Timestamp Manager",
            password,
            company,
            "manager",
        )
        token_response = client.post(
            "/api/auth/login",
            json={
                "email": "audit-timestamp-manager@example.com",
                "password": password,
            },
        )
        assert token_response.status_code == 200
        headers = {
            "Authorization": f"Bearer {token_response.json()['access_token']}"
        }

        created = client.post(
            "/api/contracts",
            headers=headers,
            json={
                "company_id": company,
                "contract_number": "AUD-TIME-001",
                "title": "Timestamp integrity regression",
            },
        )
        assert created.status_code == 201

        events = client.get(
            f"/api/audit?company_id={company}&limit=20",
            headers=headers,
        )
        assert events.status_code == 200
        chained = [event for event in events.json() if event["event_hash"]]
        assert len(chained) == 1
        target = chained[0]

        with connect() as db:
            db.execute("DROP TRIGGER prevent_audit_event_update")
            db.execute(
                "UPDATE audit_events SET occurred_at=? WHERE id=?",
                ("2099-01-01T00:00:00.000000+00:00", target["id"]),
            )

        integrity = client.get(
            f"/api/audit/integrity?company_id={company}",
            headers=headers,
        )
        assert integrity.status_code == 200
        payload = integrity.json()
        assert payload["valid"] is False
        assert payload["chain_valid"] is False
        assert payload["first_invalid_event_id"] == target["id"]
        assert payload["integrity_errors"] >= 1

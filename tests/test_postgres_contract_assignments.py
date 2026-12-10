"""PostgreSQL-only integration coverage for account-bound contract obligations."""
from __future__ import annotations

import hashlib
import hmac
import os
import time
import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import connect, is_postgres
from app.main import app

pytestmark = pytest.mark.skipif(
    not is_postgres(), reason="PostgreSQL integration requires DATABASE_URL."
)


def _set_business_context(db, company_id: str, user_id: int) -> None:
    issued_at = str(int(time.time()))
    signature = hmac.new(
        os.environ["HOLDING_RLS_SECRET"].encode("utf-8"),
        f"{company_id}:{user_id}:{issued_at}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    for setting, value in (
        ("holding.company_id", company_id),
        ("holding.user_id", str(user_id)),
        ("holding.issued_at", issued_at),
        ("holding.signature", signature),
    ):
        db.execute("SELECT set_config(?, ?, true)", (setting, value))


def _login(client, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_postgres_assignment_directory_inbox_and_database_guard(monkeypatch):
    import psycopg

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:10]
    company = "pg-obligation-assignment-" + suffix
    other_company = "pg-obligation-other-" + suffix
    assigner_email = f"assigner-{suffix}@example.com"
    assignee_email = f"assignee-{suffix}@example.com"
    peer_email = f"peer-{suffix}@example.com"
    foreign_email = f"foreign-{suffix}@example.com"
    assigner_id = create_user_membership(
        assigner_email, "PG Assignment Manager", "Assign-Manager-Password-2026", company, "specialist"
    )
    assignee_id = create_user_membership(
        assignee_email, "PG Assigned Member", "Assign-Member-Password-2026", company, "user"
    )
    peer_id = create_user_membership(
        peer_email, "PG Peer Member", "Assign-Peer-Password-2026", company, "user"
    )
    foreign_id = create_user_membership(
        foreign_email, "PG Foreign Member", "Assign-Foreign-Password-2026", other_company, "user"
    )

    with TestClient(app) as client:
        manager_headers = _login(client, assigner_email, "Assign-Manager-Password-2026")
        contract = client.post("/api/contracts", headers=manager_headers, json={
            "company_id": company, "contract_number": "PG-ASSIGN-" + suffix,
            "title": "قرارداد تخصیص مسئول",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            headers=manager_headers,
            json={
                "title": "پیگیری تحویل مستندات",
                "responsible_person": "مسئولیت قدیمی",
                "due_date": (date.today() + timedelta(days=9)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation_id = created.json()["id"]

        directory = client.get(
            f"/api/contract-obligations/assignees?company_id={company}",
            headers=manager_headers,
        )
        assert directory.status_code == 200, directory.text
        assert {row["user_id"] for row in directory.json()} == {assigner_id, assignee_id, peer_id}
        assert all(set(row) == {"user_id", "full_name"} for row in directory.json())
        assert foreign_id not in {row["user_id"] for row in directory.json()}

        outside_assignment = client.put(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee?company_id={company}",
            headers=manager_headers, json={"assigned_user_id": foreign_id},
        )
        assert outside_assignment.status_code == 422
        assigned = client.put(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee?company_id={company}",
            headers=manager_headers, json={"assigned_user_id": assignee_id},
        )
        assert assigned.status_code == 200, assigned.text
        assert assigned.json()["responsible_person"] == "مسئولیت قدیمی"

        assignee_headers = _login(client, assignee_email, "Assign-Member-Password-2026")
        mine = client.get(
            f"/api/contract-obligations/mine?company_id={company}", headers=assignee_headers
        )
        assert mine.status_code == 200, mine.text
        assert [item["id"] for item in mine.json()] == [obligation_id]

        peer_headers = _login(client, peer_email, "Assign-Peer-Password-2026")
        peer_mine = client.get(
            f"/api/contract-obligations/mine?company_id={company}", headers=peer_headers
        )
        assert peer_mine.status_code == 200 and peer_mine.json() == []

        foreign_headers = _login(client, foreign_email, "Assign-Foreign-Password-2026")
        cross_company = client.get(
            f"/api/contract-obligations/mine?company_id={company}", headers=foreign_headers
        )
        assert cross_company.status_code == 403

        unassigned = client.put(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee?company_id={company}",
            headers=manager_headers, json={"assigned_user_id": None},
        )
        assert unassigned.status_code == 200, unassigned.text
        assert unassigned.json()["assigned_user_id"] is None
        assert unassigned.json()["responsible_person"] == "مسئولیت قدیمی"

    # Bypass the API and prove that the trigger itself rejects a cross-tenant ID.
    with connect() as db:
        _set_business_context(db, company, assigner_id)
        db.execute("SAVEPOINT assignment_guard")
        try:
            with pytest.raises(psycopg.errors.CheckViolation):
                db.execute(
                    "UPDATE contract_obligations SET assigned_user_id=? "
                    "WHERE id=? AND company_id=?",
                    (foreign_id, obligation_id, company),
                )
        finally:
            # The adapter exposes DB-API commit/rollback rather than psycopg.transaction().
            db.execute("ROLLBACK TO SAVEPOINT assignment_guard")
            db.execute("RELEASE SAVEPOINT assignment_guard")
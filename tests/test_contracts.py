from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import DB_PATH, connect


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def test_contract_creation_listing_and_company_scope():
    with TestClient(app) as client:
        created = client.post("/api/contracts", json={
            "company_id": "company-a", "contract_number": "C-001", "title": "قرارداد نمونه"
        })
        assert created.status_code == 201
        assert created.json()["status"] == "draft"
        assert len(client.get("/api/contracts?company_id=company-a").json()) == 1
        assert client.get("/api/contracts?company_id=company-b").json() == []


def test_archive_is_blocked_until_current_version_approved():
    with TestClient(app) as client:
        item = client.post("/api/contracts", json={
            "company_id": "company-a", "contract_number": "C-002", "title": "قرارداد دوم"
        }).json()
        blocked = client.post(f"/api/contracts/{item['id']}/transition?target=archived&company_id=company-a")
        assert blocked.status_code == 409
        assert client.post(f"/api/contracts/{item['id']}/transition?target=review&company_id=company-a").status_code == 200
        # Approval cannot be bypassed through the generic transition endpoint.
        approved = client.post(f"/api/contracts/{item['id']}/transition?target=approved&company_id=company-a")
        assert approved.status_code == 409
        # All configured approval stages must approve the current version first.
        for stage in ("legal", "finance", "executive"):
            decision = client.post(f"/api/contracts/{item['id']}/approvals?company_id=company-a", json={
                "stage": stage, "approver_id": f"{stage}-tester", "decision": "approved"
            })
            assert decision.status_code == 200
        archived = client.post(f"/api/contracts/{item['id']}/transition?target=archived&company_id=company-a")
        assert archived.status_code == 200
        assert archived.json()["status"] == "approved"
        assert archived.json()["archive_status"] == "archived"
        assert archived.json()["archived_at"]
        assert archived.json()["archived_by"] == "development-archive"
        assert client.get("/api/contracts?company_id=company-a&status=archived").json()[0]["id"] == item["id"]
        assert client.get("/api/contracts?company_id=company-a&archive_status=archived").json()[0]["id"] == item["id"]
        assert client.get("/api/contracts?company_id=company-a&archive_status=active").json() == []
        duplicate_archive = client.post(f"/api/contracts/{item['id']}/transition?target=archived&company_id=company-a")
        assert duplicate_archive.status_code == 409
        post_archive_transition = client.post(f"/api/contracts/{item['id']}/transition?target=review&company_id=company-a")
        assert post_archive_transition.status_code == 409


def test_duplicate_contract_number_within_company_is_rejected():
    with TestClient(app) as client:
        payload = {"company_id": "company-a", "contract_number": "C-003", "title": "اول"}
        assert client.post("/api/contracts", json=payload).status_code == 201
        assert client.post("/api/contracts", json={**payload, "title": "دوم"}).status_code == 409



def test_contract_obligation_register_tracks_overdue_due_today_and_resolution():
    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": "company-obligations",
            "contract_number": "OBL-LOCAL-001",
            "title": "قرارداد خدمات دوره‌ای",
        })
        assert contract.status_code == 201
        contract_id = contract.json()["id"]

        overdue_due = date.today() - timedelta(days=2)
        overdue_reminder = date.today() - timedelta(days=5)
        overdue = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=company-obligations",
            json={
                "title": "پرداخت مرحله اول",
                "obligation_type": "payment",
                "responsible_person": "واحد مالی",
                "due_date": overdue_due.isoformat(),
                "reminder_date": overdue_reminder.isoformat(),
            },
        )
        assert overdue.status_code == 201
        assert overdue.json()["due_state"] == "overdue"
        assert overdue.json()["days_to_due"] == -2

        due_today = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=company-obligations",
            json={
                "title": "ارسال صورت‌جلسه",
                "obligation_type": "report",
                "due_date": date.today().isoformat(),
                "reminder_date": (date.today() - timedelta(days=1)).isoformat(),
            },
        )
        assert due_today.status_code == 201
        assert due_today.json()["due_state"] == "due_today"

        invalid_reminder = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=company-obligations",
            json={
                "title": "یادآوری نامعتبر",
                "due_date": date.today().isoformat(),
                "reminder_date": (date.today() + timedelta(days=1)).isoformat(),
            },
        )
        assert invalid_reminder.status_code == 422

        register = client.get(
            "/api/contract-obligations?company_id=company-obligations&overdue_only=true"
        )
        assert register.status_code == 200
        assert [row["id"] for row in register.json()] == [overdue.json()["id"]]

        company_other = client.get("/api/contract-obligations?company_id=another-company")
        assert company_other.status_code == 200
        assert company_other.json() == []
        wrong_scope = client.get(
            f"/api/contracts/{contract_id}/obligations?company_id=another-company"
        )
        assert wrong_scope.status_code == 404

        started = client.post(
            f"/api/contracts/{contract_id}/obligations/{overdue.json()['id']}/transition"
            "?company_id=company-obligations&target=in_progress",
            json={},
        )
        assert started.status_code == 200
        assert started.json()["status"] == "in_progress"

        no_note = client.post(
            f"/api/contracts/{contract_id}/obligations/{overdue.json()['id']}/transition"
            "?company_id=company-obligations&target=completed",
            json={},
        )
        assert no_note.status_code == 422

        completed = client.post(
            f"/api/contracts/{contract_id}/obligations/{overdue.json()['id']}/transition"
            "?company_id=company-obligations&target=completed",
            json={"resolution_note": "تعهد انجام و مستند دریافت شد"},
        )
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"
        assert completed.json()["due_state"] == "resolved"
        assert completed.json()["resolution_note"] == "تعهد انجام و مستند دریافت شد"

        terminal = client.post(
            f"/api/contracts/{contract_id}/obligations/{overdue.json()['id']}/transition"
            "?company_id=company-obligations&target=in_progress",
            json={},
        )
        assert terminal.status_code == 409

        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "DELETE FROM contract_obligations WHERE id=?",
                    (overdue.json()["id"],),
                )


def test_contract_obligation_database_prevents_cross_contract_reassignment():
    with TestClient(app) as client:
        first = client.post("/api/contracts", json={
            "company_id": "company-obligation-guards",
            "contract_number": "OBL-GUARD-1", "title": "قرارداد اول",
        }).json()
        second = client.post("/api/contracts", json={
            "company_id": "company-obligation-guards",
            "contract_number": "OBL-GUARD-2", "title": "قرارداد دوم",
        }).json()
        created = client.post(
            f"/api/contracts/{first['id']}/obligations?company_id=company-obligation-guards",
            json={"title": "تعهد ثابت", "due_date": (date.today() + timedelta(days=12)).isoformat()},
        )
        assert created.status_code == 201
        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE contract_obligations SET contract_id=? WHERE id=?",
                    (second["id"], created.json()["id"]),
                )

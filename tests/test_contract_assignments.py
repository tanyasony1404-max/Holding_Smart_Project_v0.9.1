from datetime import date, timedelta
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import connect
from app.main import app


def setup_function():
    from app.database import DB_PATH
    if DB_PATH.exists():
        DB_PATH.unlink()


def _login(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_company_scoped_assignment_and_personal_inbox():
    assigner_email = "obligation.assigner@example.com"
    assigned_email = "obligation.assigned@example.com"
    peer_email = "obligation.peer@example.com"
    foreign_email = "obligation.foreign@example.com"

    with TestClient(app) as client:
        assigner_id = create_user_membership(
            assigner_email, "مدیر پیگیری", "Assigner-Password-2026", "company-assign", "specialist"
        )
        assigned_id = create_user_membership(
            assigned_email, "مسئول تحویل", "Assigned-Password-2026", "company-assign", "user"
        )
        peer_id = create_user_membership(
            peer_email, "همکار دیگر", "Peer-Password-2026", "company-assign", "user"
        )
        foreign_id = create_user_membership(
            foreign_email, "عضو شرکت دیگر", "Foreign-Password-2026", "company-foreign", "user"
        )

        contract = client.post("/api/contracts", json={
            "company_id": "company-assign",
            "contract_number": "ASSIGN-001",
            "title": "قرارداد دارای مسئول پیگیری",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        obligation = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=company-assign",
            json={
                "title": "تحویل مستندات مرحله اول",
                "obligation_type": "delivery",
                "responsible_person": "مسئولیت ثبت‌شده قبلی",
                "due_date": (date.today() + timedelta(days=7)).isoformat(),
            },
        )
        assert obligation.status_code == 201, obligation.text
        obligation_id = obligation.json()["id"]

        assigner_headers = _login(client, assigner_email, "Assigner-Password-2026")
        members = client.get(
            "/api/contract-obligations/assignees?company_id=company-assign",
            headers=assigner_headers,
        )
        assert members.status_code == 200, members.text
        assert {row["user_id"] for row in members.json()} == {assigner_id, assigned_id, peer_id}
        assert all(set(row) == {"user_id", "full_name"} for row in members.json())
        assert "email" not in str(members.json()).lower()
        assert foreign_id not in {row["user_id"] for row in members.json()}

        forbidden = client.put(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee?company_id=company-assign",
            headers=assigner_headers,
            json={"assigned_user_id": foreign_id},
        )
        assert forbidden.status_code == 422

        assigned = client.put(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee?company_id=company-assign",
            headers=assigner_headers,
            json={"assigned_user_id": assigned_id},
        )
        assert assigned.status_code == 200, assigned.text
        assert assigned.json()["assigned_user_id"] == assigned_id
        # The account assignment must not overwrite the legacy free-text owner.
        assert assigned.json()["responsible_person"] == "مسئولیت ثبت‌شده قبلی"

        assigned_headers = _login(client, assigned_email, "Assigned-Password-2026")
        mine = client.get(
            "/api/contract-obligations/mine?company_id=company-assign",
            headers=assigned_headers,
        )
        assert mine.status_code == 200, mine.text
        assert [row["id"] for row in mine.json()] == [obligation_id]
        assert mine.json()[0]["contract_number"] == "ASSIGN-001"

        peer_headers = _login(client, peer_email, "Peer-Password-2026")
        peer_mine = client.get(
            "/api/contract-obligations/mine?company_id=company-assign",
            headers=peer_headers,
        )
        assert peer_mine.status_code == 200
        assert peer_mine.json() == []

        foreign_headers = _login(client, foreign_email, "Foreign-Password-2026")
        cross_company = client.get(
            "/api/contract-obligations/mine?company_id=company-assign",
            headers=foreign_headers,
        )
        assert cross_company.status_code == 403

        removed = client.put(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee?company_id=company-assign",
            headers=assigner_headers,
            json={"assigned_user_id": None},
        )
        assert removed.status_code == 200, removed.text
        assert removed.json()["assigned_user_id"] is None
        assert removed.json()["responsible_person"] == "مسئولیت ثبت‌شده قبلی"
        mine_after_unassign = client.get(
            "/api/contract-obligations/mine?company_id=company-assign",
            headers=assigned_headers,
        )
        assert mine_after_unassign.status_code == 200
        assert mine_after_unassign.json() == []

        # The SQLite trigger remains effective if an application route is bypassed.
        with connect() as db:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(
                    "UPDATE contract_obligations SET assigned_user_id=? WHERE id=?",
                    (foreign_id, obligation_id),
                )

        # An assigned member cannot be removed or deactivated before reassignment.
        with connect() as db:
            db.execute(
                "UPDATE contract_obligations SET assigned_user_id=? WHERE id=?",
                (assigned_id, obligation_id),
            )
            # Updating the role alone retains company membership.
            db.execute(
                "UPDATE company_memberships SET role='specialist' WHERE user_id=? AND company_id=? AND role='user'",
                (assigned_id, "company-assign"),
            )
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(
                    "DELETE FROM company_memberships WHERE user_id=? AND company_id=? AND role='specialist'",
                    (assigned_id, "company-assign"),
                )
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("UPDATE auth_users SET is_active=0 WHERE id=?", (assigned_id,))
            db.execute("UPDATE contract_obligations SET assigned_user_id=NULL WHERE id=?", (obligation_id,))
            db.execute(
                "DELETE FROM company_memberships WHERE user_id=? AND company_id=? AND role='specialist'",
                (assigned_id, "company-assign"),
            )
            db.execute("UPDATE auth_users SET is_active=0 WHERE id=?", (assigned_id,))


def test_personal_inbox_requires_login_even_in_local_development():
    with TestClient(app) as client:
        response = client.get("/api/contract-obligations/mine?company_id=company-demo")
        assert response.status_code == 401

def test_assignment_routes_require_authentication_and_html_loads_module():
    with TestClient(app) as client:
        assignees = client.get("/api/contract-obligations/assignees?company_id=company-demo")
        mine = client.get("/api/contract-obligations/mine?company_id=company-demo")
        assign = client.put(
            "/api/contracts/1/obligations/1/assignee?company_id=company-demo",
            json={"assigned_user_id": None},
        )
        assert assignees.status_code == 401
        assert mine.status_code == 401
        assert assign.status_code == 401
        dashboard = client.get("/")
        assert dashboard.status_code == 200
        assert '/static/contract_assignments.js' in dashboard.text


def test_assignment_payload_requires_explicit_null_or_user_id():
    with TestClient(app) as client:
        response = client.put(
            "/api/contracts/1/obligations/1/assignee?company_id=company-demo",
            json={},
        )
        assert response.status_code == 422



def test_obligation_assignment_idempotency_replays_after_close_and_handles_noop(monkeypatch):
    manager_email = "obligation.idem.manager@example.com"
    assignee_email = "obligation.idem.assignee@example.com"
    password = "Obligation-Idempotency-2026!"
    with TestClient(app) as client:
        create_user_membership(
            manager_email, "مدیر تخصیص آزمون", password,
            "company-obligation-assignment-idem", "manager"
        )
        assignee_id = create_user_membership(
            assignee_email, "مسئول تعهد آزمون", password,
            "company-obligation-assignment-idem", "user"
        )
        headers = _login(client, manager_email, password)
        company = "company-obligation-assignment-idem"
        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "OBL-ASSIGN-IDEM-001",
            "title": "قرارداد آزمون تخصیص تکرارناپذیر",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        obligation = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            headers=headers,
            json={
                "title": "تحویل گزارش آزمون",
                "obligation_type": "report",
                "due_date": (date.today() + timedelta(days=8)).isoformat(),
            },
        )
        assert obligation.status_code == 201, obligation.text
        obligation_id = obligation.json()["id"]
        url = (
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee"
            f"?company_id={company}"
        )
        assignment_payload = {"assigned_user_id": assignee_id}
        assignment_headers = {"Idempotency-Key": "obligation-assignment-idempotency-2026"}

        first = client.put(url, headers={**headers, **assignment_headers}, json=assignment_payload)
        assert first.status_code == 200, first.text
        assert first.json()["assigned_user_id"] == assignee_id
        replay = client.put(url, headers={**headers, **assignment_headers}, json=assignment_payload)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        # An identical assignment is a real idempotent no-op with a stored response.
        noop_headers = {"Idempotency-Key": "obligation-assignment-noop-2026"}
        noop = client.put(url, headers={**headers, **noop_headers}, json=assignment_payload)
        assert noop.status_code == 200, noop.text
        noop_replay = client.put(url, headers={**headers, **noop_headers}, json=assignment_payload)
        assert noop_replay.status_code == 200
        assert noop_replay.headers.get("idempotency-replayed") == "true"
        assert noop_replay.json() == noop.json()

        completed = client.post(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=completed",
            headers=headers,
            json={"resolution_note": "گزارش دریافت و تأیید شد"},
        )
        assert completed.status_code == 200, completed.text

        replay_after_close = client.put(
            url, headers={**headers, **assignment_headers}, json=assignment_payload
        )
        assert replay_after_close.status_code == 200, replay_after_close.text
        assert replay_after_close.headers.get("idempotency-replayed") == "true"
        assert replay_after_close.json() == first.json()

        mismatch = client.put(
            url,
            headers={**headers, **assignment_headers},
            json={"assigned_user_id": None},
        )
        assert mismatch.status_code == 409, mismatch.text

        with connect() as db:
            assigned_events = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract_obligation' AND entity_id=? "
                "AND action='contract_obligation.assigned'",
                (company, str(obligation_id)),
            ).fetchone()["total"]
            idem_rows = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.obligation.assign'",
                (company,),
            ).fetchone()["total"]
        assert assigned_events == 1
        assert idem_rows == 2


def _raise_obligation_audit_outage(*args, **kwargs):
    raise OSError("simulated obligation audit store outage")


def test_obligation_creation_rolls_back_when_audit_fails(monkeypatch):
    company = "obligation-create-audit-outage"
    key = "obligation-create-audit-failure-001"
    with TestClient(app, raise_server_exceptions=False) as client:
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "OBL-AUDIT-001",
            "title": "قرارداد آزمون ممیزی تعهد",
        })
        assert contract.status_code == 201, contract.text
        monkeypatch.setattr("app.audit.write_audit", _raise_obligation_audit_outage)
        response = client.post(
            f"/api/contracts/{contract.json()['id']}/obligations?company_id={company}",
            headers={"Idempotency-Key": key},
            json={
                "title": "تعهد آزمون ثبت ممیزی",
                "obligation_type": "delivery",
                "responsible_person": "واحد قراردادها",
                "due_date": (date.today() + timedelta(days=5)).isoformat(),
            },
        )
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated obligation audit store outage" not in response.text
        with connect() as db:
            obligations = db.execute(
                "SELECT COUNT(*) AS n FROM contract_obligations WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_obligation'
                     AND action='contract_obligation.created'""",
                (company,),
            ).fetchone()["n"]
            idempotency = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.obligation.create'
                     AND idempotency_key=?""",
                (company, key),
            ).fetchone()["n"]
        assert obligations == 0
        assert audits == 0
        assert idempotency == 0


def test_obligation_assignment_rolls_back_when_audit_fails(monkeypatch):
    company = "obligation-assign-audit-outage"
    assigner_email = "obligation.audit.assigner@example.com"
    assigned_email = "obligation.audit.assignee@example.com"
    key = "obligation-assign-audit-failure-001"
    with TestClient(app, raise_server_exceptions=False) as client:
        assigner_id = create_user_membership(
            assigner_email, "مدیر تخصیص آزمون", "Audit-Assigner-Password-2026",
            company, "specialist"
        )
        assigned_id = create_user_membership(
            assigned_email, "مسئول آزمون", "Audit-Assignee-Password-2026",
            company, "user"
        )
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "OBL-ASSIGN-AUDIT-001",
            "title": "قرارداد آزمون تخصیص ممیزی",
        })
        assert contract.status_code == 201, contract.text
        obligation = client.post(
            f"/api/contracts/{contract.json()['id']}/obligations?company_id={company}",
            json={
                "title": "تعهد برای آزمون تخصیص",
                "obligation_type": "delivery",
                "responsible_person": "مسئول قبلی",
                "due_date": (date.today() + timedelta(days=5)).isoformat(),
            },
        )
        assert obligation.status_code == 201, obligation.text
        headers = _login(client, assigner_email, "Audit-Assigner-Password-2026")
        headers["Idempotency-Key"] = key
        monkeypatch.setattr("app.audit.write_audit", _raise_obligation_audit_outage)
        response = client.put(
            f"/api/contracts/{contract.json()['id']}/obligations/{obligation.json()['id']}/assignee?company_id={company}",
            headers=headers,
            json={"assigned_user_id": assigned_id},
        )
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated obligation audit store outage" not in response.text
        with connect() as db:
            row = db.execute(
                "SELECT assigned_user_id FROM contract_obligations WHERE id=? AND company_id=?",
                (obligation.json()["id"], company),
            ).fetchone()
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_obligation'
                     AND action='contract_obligation.assigned'""",
                (company,),
            ).fetchone()["n"]
            idempotency = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.obligation.assign'
                     AND idempotency_key=?""",
                (company, key),
            ).fetchone()["n"]
        assert row["assigned_user_id"] is None
        assert audits == 0
        assert idempotency == 0

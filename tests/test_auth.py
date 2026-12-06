from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.main import app
from app.database import DB_PATH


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


def test_authentication_company_membership_and_role_enforcement(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "reader@example.test", "Reader", "Reader-Strong-Pass-2026",
            "company-a", "user"
        )
        create_user_membership(
            "specialist@example.test", "Specialist", "Specialist-Strong-2026",
            "company-a", "specialist"
        )

        assert client.get("/api/contracts?company_id=company-a").status_code == 401

        reader_token = login(
            client, "reader@example.test", "Reader-Strong-Pass-2026"
        )
        reader_headers = {"Authorization": f"Bearer {reader_token}"}

        assert client.get(
            "/api/auth/me", headers=reader_headers
        ).json()["memberships"] == [{"company_id": "company-a", "role": "user"}]
        assert client.get(
            "/api/contracts?company_id=company-a", headers=reader_headers
        ).status_code == 200
        assert client.get(
            "/api/contracts?company_id=company-b", headers=reader_headers
        ).status_code == 403

        denied_write = client.post("/api/contracts", headers=reader_headers, json={
            "company_id": "company-a",
            "contract_number": "DENIED-1",
            "title": "نباید ایجاد شود",
        })
        assert denied_write.status_code == 403

        specialist_token = login(
            client, "specialist@example.test", "Specialist-Strong-2026"
        )
        specialist_headers = {"Authorization": f"Bearer {specialist_token}"}
        created = client.post("/api/contracts", headers=specialist_headers, json={
            "company_id": "company-a",
            "contract_number": "ALLOWED-1",
            "title": "قرارداد مجاز",
        })
        assert created.status_code == 201

        cross_company_write = client.post(
            "/api/contracts", headers=specialist_headers, json={
                "company_id": "company-b",
                "contract_number": "CROSS-1",
                "title": "نباید در شرکت دیگر ساخته شود",
            }
        )
        assert cross_company_write.status_code == 403

        logged_out = client.post("/api/auth/logout", headers=reader_headers)
        assert logged_out.status_code == 200
        assert client.get("/api/auth/me", headers=reader_headers).status_code == 401


def test_login_rejects_wrong_password_and_short_password(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "secure@example.test", "Secure User", "Correct-Password-2026",
            "company-secure", "user"
        )
        wrong = client.post("/api/auth/login", json={
            "email": "secure@example.test", "password": "incorrect-password"
        })
        assert wrong.status_code == 401

        no_membership = client.get("/api/commercial/suppliers?company_id=company-secure")
        assert no_membership.status_code == 401


def test_approval_stage_roles_and_authenticated_approver_attribution(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "author@example.test", "Contract Author", "Author-Strong-Password-2026",
            "holding-x", "specialist"
        )
        create_user_membership(
            "reviewer@example.test", "Department Manager", "Reviewer-Strong-Pass-26",
            "holding-x", "manager"
        )
        create_user_membership(
            "executive@example.test", "Executive Manager", "Executive-Strong-2026",
            "holding-x", "senior_manager"
        )
        author = login(client, "author@example.test", "Author-Strong-Password-2026")
        reviewer = login(client, "reviewer@example.test", "Reviewer-Strong-Pass-26")
        executive = login(client, "executive@example.test", "Executive-Strong-2026")
        author_headers = {"Authorization": f"Bearer {author}"}
        reviewer_headers = {"Authorization": f"Bearer {reviewer}"}
        executive_headers = {"Authorization": f"Bearer {executive}"}

        contract = client.post("/api/contracts", headers=author_headers, json={
            "company_id": "holding-x", "contract_number": "AUTH-APP-1",
            "title": "قرارداد آزمون مجوزها"
        }).json()
        cid = contract["id"]
        assert client.post(f"/api/contracts/{cid}/submit", headers=author_headers).status_code == 200

        executive_too_early = client.post(
            f"/api/contracts/{cid}/approvals", headers=reviewer_headers, json={
                "stage": "legal", "approver_id": "forged@example.test",
                "decision": "approved"
            }
        )
        assert executive_too_early.status_code == 200

        finance = client.post(
            f"/api/contracts/{cid}/approvals", headers=reviewer_headers, json={
                "stage": "finance", "approver_id": "another-forgery@example.test",
                "decision": "approved"
            }
        )
        assert finance.status_code == 200

        denied_executive = client.post(
            f"/api/contracts/{cid}/approvals", headers=reviewer_headers, json={
                "stage": "executive", "approver_id": "forged@example.test",
                "decision": "approved"
            }
        )
        assert denied_executive.status_code == 403

        approved = client.post(
            f"/api/contracts/{cid}/approvals", headers=executive_headers, json={
                "stage": "executive", "approver_id": "forged@example.test",
                "decision": "approved"
            }
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"

        audit = client.get(
            f"/api/contracts/{cid}/approvals?company_id=holding-x",
            headers=author_headers,
        )
        assert audit.status_code == 200
        assert [row["approver_id"] for row in audit.json()] == [
            "reviewer@example.test",
            "reviewer@example.test",
            "executive@example.test",
        ]

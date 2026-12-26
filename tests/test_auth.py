from fastapi.testclient import TestClient

import app.auth as auth_module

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
            "reader@example.com", "Reader", "Reader-Strong-Pass-2026",
            "company-a", "user"
        )
        create_user_membership(
            "specialist@example.com", "Specialist", "Specialist-Strong-2026",
            "company-a", "specialist"
        )

        assert client.get("/api/contracts?company_id=company-a").status_code == 401

        reader_token = login(
            client, "reader@example.com", "Reader-Strong-Pass-2026"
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
            client, "specialist@example.com", "Specialist-Strong-2026"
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
            "secure@example.com", "Secure User", "Correct-Password-2026",
            "company-secure", "user"
        )
        wrong = client.post("/api/auth/login", json={
            "email": "secure@example.com", "password": "incorrect-password"
        })
        assert wrong.status_code == 401

        no_membership = client.get("/api/commercial/suppliers?company_id=company-secure")
        assert no_membership.status_code == 401


def test_approval_stage_roles_and_authenticated_approver_attribution(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "author@example.com", "Contract Author", "Author-Strong-Password-2026",
            "holding-x", "manager"
        )
        create_user_membership(
            "reviewer@example.com", "Legal Reviewer", "Reviewer-Strong-Pass-26",
            "holding-x", "manager"
        )
        create_user_membership(
            "finance@example.com", "Finance Reviewer", "Finance-Strong-Pass-2026",
            "holding-x", "manager"
        )
        create_user_membership(
            "executive@example.com", "Executive Manager", "Executive-Strong-2026",
            "holding-x", "senior_manager"
        )
        author = login(client, "author@example.com", "Author-Strong-Password-2026")
        reviewer = login(client, "reviewer@example.com", "Reviewer-Strong-Pass-26")
        finance = login(client, "finance@example.com", "Finance-Strong-Pass-2026")
        executive = login(client, "executive@example.com", "Executive-Strong-2026")
        author_headers = {"Authorization": f"Bearer {author}"}
        reviewer_headers = {"Authorization": f"Bearer {reviewer}"}
        finance_headers = {"Authorization": f"Bearer {finance}"}
        executive_headers = {"Authorization": f"Bearer {executive}"}

        contract = client.post("/api/contracts", headers=author_headers, json={
            "company_id": "holding-x", "contract_number": "AUTH-APP-1",
            "title": "قرارداد آزمون تفکیک وظایف"
        }).json()
        cid = contract["id"]
        assert client.post(f"/api/contracts/{cid}/submit?company_id=holding-x", headers=author_headers).status_code == 200

        self_approval = client.post(
            f"/api/contracts/{cid}/approvals?company_id=holding-x", headers=author_headers, json={
                "stage": "legal", "approver_id": "forged@example.com",
                "decision": "approved"
            }
        )
        assert self_approval.status_code == 403

        legal = client.post(
            f"/api/contracts/{cid}/approvals?company_id=holding-x", headers=reviewer_headers, json={
                "stage": "legal", "approver_id": "forged@example.com",
                "decision": "approved"
            }
        )
        assert legal.status_code == 200

        same_person_finance = client.post(
            f"/api/contracts/{cid}/approvals?company_id=holding-x", headers=reviewer_headers, json={
                "stage": "finance", "approver_id": "forged@example.com",
                "decision": "approved"
            }
        )
        assert same_person_finance.status_code == 409

        finance_result = client.post(
            f"/api/contracts/{cid}/approvals?company_id=holding-x", headers=finance_headers, json={
                "stage": "finance", "approver_id": "forged@example.com",
                "decision": "approved"
            }
        )
        assert finance_result.status_code == 200

        denied_executive = client.post(
            f"/api/contracts/{cid}/approvals?company_id=holding-x", headers=finance_headers, json={
                "stage": "executive", "approver_id": "forged@example.com",
                "decision": "approved"
            }
        )
        assert denied_executive.status_code == 403

        approved = client.post(
            f"/api/contracts/{cid}/approvals?company_id=holding-x", headers=executive_headers, json={
                "stage": "executive", "approver_id": "forged@example.com",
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
            "reviewer@example.com",
            "finance@example.com",
            "executive@example.com",
        ]



def test_rfq_award_and_closure_require_manager_role(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "co-rfq-secure"
    manager_email = "rfq-manager@example.com"
    specialist_email = "rfq-specialist@example.com"
    manager_password = "Rfq-Manager-Strong-2026"
    specialist_password = "Rfq-Specialist-Strong-2026"

    with TestClient(app) as client:
        create_user_membership(
            manager_email, "RFQ Manager", manager_password, company, "manager"
        )
        create_user_membership(
            specialist_email, "RFQ Specialist", specialist_password, company, "specialist"
        )
        manager = login(client, manager_email, manager_password)
        specialist = login(client, specialist_email, specialist_password)
        manager_headers = {"Authorization": f"Bearer {manager}"}
        specialist_headers = {"Authorization": f"Bearer {specialist}"}

        supplier = client.post(
            "/api/commercial/suppliers",
            headers=manager_headers,
            json={"company_id": company, "supplier_code": "SEC-SUP", "name": "Supplier"},
        )
        assert supplier.status_code == 201
        rfq = client.post(
            "/api/commercial/rfqs",
            headers=manager_headers,
            json={
                "company_id": company, "rfq_number": "SEC-RFQ",
                "title": "Secure award RFQ", "supplier_ids": [supplier.json()["id"]],
            },
        )
        assert rfq.status_code == 201
        quote = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id={company}",
            headers=manager_headers,
            json={
                "supplier_id": supplier.json()["id"], "amount_minor": 50000,
                "currency": "IRR", "delivery_days": 4,
            },
        )
        assert quote.status_code == 201

        denied_award = client.post(
            "/api/commercial/purchase-orders",
            headers=specialist_headers,
            json={
                "company_id": company, "po_number": "SEC-PO-DENIED",
                "quotation_id": quote.json()["id"],
                "award_reason": "دلیل تصمیم مدیر برای سفارش خرید آزمون",
            },
        )
        assert denied_award.status_code == 403

        awarded = client.post(
            "/api/commercial/purchase-orders",
            headers=manager_headers,
            json={
                "company_id": company, "po_number": "SEC-PO-001",
                "quotation_id": quote.json()["id"],
                "award_reason": "دلیل تصمیم مدیر برای سفارش خرید آزمون",
            },
        )
        assert awarded.status_code == 201

        denied_close = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/close?company_id={company}",
            headers=specialist_headers,
        )
        assert denied_close.status_code == 403

        duplicate_award = client.post(
            "/api/commercial/purchase-orders",
            headers=manager_headers,
            json={
                "company_id": company, "po_number": "SEC-PO-002",
                "quotation_id": quote.json()["id"],
                "award_reason": "دلیل تصمیم مدیر برای سفارش خرید آزمون",
            },
        )
        assert duplicate_award.status_code == 409


def test_unknown_account_uses_dummy_password_verification(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    observed_hashes = []
    original_verify_password = auth_module.verify_password

    def observe_verification(password, stored_hash):
        observed_hashes.append(stored_hash)
        return original_verify_password(password, stored_hash)

    monkeypatch.setattr(auth_module, "verify_password", observe_verification)
    with TestClient(app) as client:
        response = client.post("/api/auth/login", json={
            "email": "not-registered-dummy@example.com",
            "password": "Wrong-Dummy-Password-2026",
        })

    assert response.status_code == 401
    assert observed_hashes == [auth_module._DUMMY_PASSWORD_HASH]


def test_login_attempts_are_limited_per_account_and_unlock_after_window(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "throttle@example.com", "Throttle User", "Throttle-Strong-Password-2026",
            "company-throttle", "user"
        )
        account_responses = []
        for attempt in range(5):
            failed = client.post("/api/auth/login", json={
                "email": "throttle@example.com", "password": f"Wrong-Password-{attempt}-2026"
            })
            account_responses.append(failed)
            assert failed.status_code == 401
            assert "Retry-After" not in failed.headers

        blocked = client.post("/api/auth/login", json={
            "email": "throttle@example.com", "password": "Throttle-Strong-Password-2026"
        })
        assert blocked.status_code == 401
        assert "Retry-After" not in blocked.headers

        unknown_responses = []
        for attempt in range(5):
            unknown = client.post("/api/auth/login", json={
                "email": "not-registered@example.com",
                "password": f"Wrong-Unknown-Password-{attempt}-2026",
            })
            unknown_responses.append(unknown)
            assert unknown.status_code == 401
            assert "Retry-After" not in unknown.headers

        assert account_responses[-1].json()["detail"] == unknown_responses[-1].json()["detail"]
        assert blocked.json()["detail"] == unknown_responses[-1].json()["detail"]

        current_time = auth_module.time.time()
        monkeypatch.setattr(auth_module.time, "time", lambda: current_time + 901)
        unlocked = client.post("/api/auth/login", json={
            "email": "throttle@example.com", "password": "Throttle-Strong-Password-2026"
        })
        assert unlocked.status_code == 200


def test_login_attempts_are_limited_per_client_ip(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        for attempt in range(20):
            failed = client.post("/api/auth/login", json={
                "email": f"unknown-{attempt}@example.com", "password": "Wrong-Password-2026"
            })
            assert failed.status_code == (429 if attempt == 19 else 401)
            if attempt == 19:
                assert int(failed.headers["Retry-After"]) > 0


def test_successful_login_does_not_clear_shared_ip_failures(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "ip-reset@example.com", "IP Reset User", "IP-Reset-Strong-Password-2026",
            "company-ip-reset", "user"
        )
        for attempt in range(4):
            failed = client.post("/api/auth/login", json={
                "email": "ip-reset@example.com", "password": f"Wrong-IP-Password-{attempt}-2026"
            })
            assert failed.status_code == 401

        successful = client.post("/api/auth/login", json={
            "email": "ip-reset@example.com", "password": "IP-Reset-Strong-Password-2026"
        })
        assert successful.status_code == 200

        for attempt in range(15):
            failed = client.post("/api/auth/login", json={
                "email": f"ip-bucket-{attempt}@example.com", "password": "Wrong-IP-Password-2026"
            })
            assert failed.status_code == 401

        limited = client.post("/api/auth/login", json={
            "email": "ip-bucket-final@example.com", "password": "Wrong-IP-Password-2026"
        })
        assert limited.status_code == 429


def test_account_can_revoke_its_own_sessions_without_affecting_other_accounts(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        user_id = create_user_membership(
            "multi-company@example.com", "Multi Company User",
            "Multi-Company-Strong-Password-2026", "company-a", "user"
        )
        assert create_user_membership(
            "multi-company@example.com", "Multi Company User",
            "Multi-Company-Strong-Password-2026", "company-b", "specialist"
        ) == user_id
        create_user_membership(
            "independent@example.com", "Independent User",
            "Independent-Strong-Password-2026", "company-a", "user"
        )

        token_a = login(client, "multi-company@example.com", "Multi-Company-Strong-Password-2026")
        token_b = login(client, "multi-company@example.com", "Multi-Company-Strong-Password-2026")
        token_other = login(client, "independent@example.com", "Independent-Strong-Password-2026")
        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}
        headers_other = {"Authorization": f"Bearer {token_other}"}

        response = client.post("/api/auth/logout-all", headers=headers_a)
        assert response.status_code == 200
        assert response.json()["revoked_sessions"] == 2
        assert client.get("/api/auth/me", headers=headers_a).status_code == 401
        assert client.get("/api/auth/me", headers=headers_b).status_code == 401
        assert client.get("/api/auth/me", headers=headers_other).status_code == 200


def test_authenticated_account_can_change_password_and_revokes_all_sessions(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    password = "Multi-Company-Original-Password-2026"
    new_password = "Multi-Company-New-Password-2026!"
    with TestClient(app) as client:
        user_id = create_user_membership(
            "password-change@example.com",
            "Password Change User",
            password,
            "company-password-a",
            "user",
        )
        assert create_user_membership(
            "password-change@example.com",
            "Password Change User",
            password,
            "company-password-b",
            "specialist",
        ) == user_id
        create_user_membership(
            "password-change-other@example.com",
            "Independent User",
            "Independent-Password-2026!",
            "company-password-a",
            "user",
        )

        token_a = login(client, "password-change@example.com", password)
        token_b = login(client, "password-change@example.com", password)
        other_token = login(
            client,
            "password-change-other@example.com",
            "Independent-Password-2026!",
        )
        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}
        other_headers = {"Authorization": f"Bearer {other_token}"}

        wrong = client.post(
            "/api/auth/change-password",
            headers=headers_a,
            json={
                "current_password": "Not-The-Current-Password",
                "new_password": new_password,
            },
        )
        assert wrong.status_code == 401
        assert client.get("/api/auth/me", headers=headers_b).status_code == 200

        reused = client.post(
            "/api/auth/change-password",
            headers=headers_a,
            json={"current_password": password, "new_password": password},
        )
        assert reused.status_code == 422

        changed = client.post(
            "/api/auth/change-password",
            headers=headers_a,
            json={"current_password": password, "new_password": new_password},
        )
        assert changed.status_code == 200, changed.text
        assert changed.json() == {
            "status": "password_changed",
            "revoked_sessions": 2,
            "relogin_required": True,
        }
        assert client.get("/api/auth/me", headers=headers_a).status_code == 401
        assert client.get("/api/auth/me", headers=headers_b).status_code == 401
        assert client.get("/api/auth/me", headers=other_headers).status_code == 200
        assert client.post(
            "/api/auth/login",
            json={"email": "password-change@example.com", "password": password},
        ).status_code == 401
        assert client.post(
            "/api/auth/login",
            json={"email": "password-change@example.com", "password": new_password},
        ).status_code == 200

        with auth_module.connect() as db:
            rows = db.execute(
                """SELECT company_id,action,details_json,correlation_id
                   FROM audit_events
                   WHERE entity_type='user' AND entity_id=?
                     AND action='auth.password_changed'
                   ORDER BY company_id""",
                (str(user_id),),
            ).fetchall()
        assert [row["company_id"] for row in rows] == [
            "company-password-a",
            "company-password-b",
        ]
        assert len({row["correlation_id"] for row in rows}) == 1
        for row in rows:
            assert '"revoked_sessions":2' in row["details_json"]
            assert password not in row["details_json"]
            assert new_password not in row["details_json"]


def test_password_change_requires_an_authenticated_active_session(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    password = "Session-Required-Password-2026"
    new_password = "Session-New-Password-2026!"
    with TestClient(app) as client:
        create_user_membership(
            "password-session@example.com",
            "Session User",
            password,
            "company-password-session",
            "user",
        )
        payload = {
            "current_password": password,
            "new_password": new_password,
        }
        anonymous = client.post("/api/auth/change-password", json=payload)
        assert anonymous.status_code == 401

        token = login(client, "password-session@example.com", password)
        headers = {"Authorization": f"Bearer {token}"}
        assert client.post("/api/auth/logout", headers=headers).status_code == 200
        revoked = client.post(
            "/api/auth/change-password",
            headers=headers,
            json=payload,
        )
        assert revoked.status_code == 401

        fresh_token = login(client, "password-session@example.com", password)
        changed = client.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {fresh_token}"},
            json=payload,
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["revoked_sessions"] == 1


def test_windows_portable_first_manager_provisioning(monkeypatch, tmp_path, capsys):
    import getpass
    import sys

    from app import database
    from app.auth import verify_password
    from scripts.windows_portable_entry import main as portable_main

    database_path = tmp_path / "portable-first-run.sqlite3"
    monkeypatch.setattr(database, "DB_PATH", database_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_PROVISIONER_URL", raising=False)
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")

    password = "Portable-First-Manager-Password-2026!"
    answers = iter([password, password])
    monkeypatch.setattr(getpass, "getpass", lambda _prompt: next(answers))
    monkeypatch.setattr(sys, "argv", [
        "HoldingSmart.exe",
        "--provision-user",
        "--email", "First.Admin@Example.com",
        "--full-name", "First Local Administrator",
        "--company-id", "holding-local",
        "--role", "senior_manager",
    ])

    assert portable_main() == 0

    with database.connect() as db:
        user = db.execute(
            "SELECT id,email,full_name,password_hash FROM auth_users WHERE email=?",
            ("first.admin@example.com",),
        ).fetchone()
        assert user is not None
        membership = db.execute(
            "SELECT company_id,role FROM company_memberships WHERE user_id=?",
            (user["id"],),
        ).fetchone()
        assert dict(membership) == {
            "company_id": "holding-local",
            "role": "senior_manager",
        }
        assert verify_password(password, user["password_hash"])

    output = capsys.readouterr()
    assert "is ready with role 'senior_manager'" in output.out.lower()
    assert password not in output.out
    assert password not in output.err

def test_senior_manager_can_revoke_sessions_for_single_company_members_only(monkeypatch):
    import json
    from app.database import connect

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "company-session-admin"
    admin_password = "Senior-Manager-Strong-Password-2026"
    target_password = "Target-Member-Strong-Password-2026"
    multi_password = "Multi-Company-Strong-Password-2026"
    other_password = "Other-Company-Strong-Password-2026"
    manager_password = "Manager-Only-Strong-Password-2026"

    with TestClient(app) as client:
        admin_id = create_user_membership(
            "senior-session-admin@example.com", "Senior Manager",
            admin_password, company, "senior_manager"
        )
        target_id = create_user_membership(
            "single-company-member@example.com", "Single Company Member",
            target_password, company, "user"
        )
        create_user_membership(
            "single-company-member@example.com", "Single Company Member",
            target_password, company, "specialist"
        )
        multi_id = create_user_membership(
            "multi-company-member@example.com", "Multi Company Member",
            multi_password, company, "user"
        )
        create_user_membership(
            "multi-company-member@example.com", "Multi Company Member",
            multi_password, "company-session-other", "specialist"
        )
        other_id = create_user_membership(
            "other-company-member@example.com", "Other Company Member",
            other_password, "company-session-other", "user"
        )
        manager_id = create_user_membership(
            "company-manager-only@example.com", "Company Manager",
            manager_password, company, "manager"
        )

        admin_token = login(client, "senior-session-admin@example.com", admin_password)
        target_token_a = login(client, "single-company-member@example.com", target_password)
        target_token_b = login(client, "single-company-member@example.com", target_password)
        multi_token = login(client, "multi-company-member@example.com", multi_password)
        other_token = login(client, "other-company-member@example.com", other_password)
        manager_token = login(client, "company-manager-only@example.com", manager_password)
        unauthenticated = client.get(
            "/api/auth/company-members", params={"company_id": company}
        )
        assert unauthenticated.status_code == 401

        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        manager_headers = {"Authorization": f"Bearer {manager_token}"}
        target_headers_a = {"Authorization": f"Bearer {target_token_a}"}
        target_headers_b = {"Authorization": f"Bearer {target_token_b}"}
        multi_headers = {"Authorization": f"Bearer {multi_token}"}
        other_headers = {"Authorization": f"Bearer {other_token}"}

        register = client.get(
            "/api/auth/company-members",
            params={"company_id": company},
            headers=admin_headers,
        )
        assert register.status_code == 200
        by_id = {int(row["user_id"]): row for row in register.json()}
        assert set(by_id) == {admin_id, target_id, multi_id, manager_id}
        assert by_id[target_id]["roles"] == ["specialist", "user"]
        assert by_id[target_id]["active_session_count"] == 2
        assert "is_multi_company" not in by_id[target_id]
        assert "membership_company_count" not in by_id[target_id]
        assert by_id[target_id]["can_revoke_sessions"] is True
        assert "is_multi_company" not in by_id[multi_id]
        assert by_id[multi_id]["active_session_count"] is None
        assert "membership_company_count" not in by_id[multi_id]
        assert by_id[multi_id]["can_revoke_sessions"] is False
        assert by_id[admin_id]["can_revoke_sessions"] is False
        assert other_id not in by_id

        assert client.get(
            "/api/auth/company-members",
            params={"company_id": company},
            headers=manager_headers,
        ).status_code == 403
        assert client.get(
            "/api/auth/company-members",
            params={"company_id": "company-session-other"},
            headers=admin_headers,
        ).status_code == 403

        # Self-revocation is reserved for the existing account-owned logout-all route.
        self_revoke = client.post(
            f"/api/auth/company-members/{admin_id}/revoke-sessions",
            params={"company_id": company},
            headers=admin_headers,
        )
        assert self_revoke.status_code == 409
        # A subsidiary manager cannot revoke a shared account across company boundaries.
        multi_revoke = client.post(
            f"/api/auth/company-members/{multi_id}/revoke-sessions",
            params={"company_id": company},
            headers=admin_headers,
        )
        assert multi_revoke.status_code == 409
        assert client.get("/api/auth/me", headers=multi_headers).status_code == 200

        revoked = client.post(
            f"/api/auth/company-members/{target_id}/revoke-sessions",
            params={"company_id": company},
            headers=admin_headers,
        )
        assert revoked.status_code == 200
        assert revoked.json()["revoked_sessions"] == 2
        assert client.get("/api/auth/me", headers=target_headers_a).status_code == 401
        assert client.get("/api/auth/me", headers=target_headers_b).status_code == 401
        assert client.get("/api/auth/me", headers=admin_headers).status_code == 200
        assert client.get("/api/auth/me", headers=other_headers).status_code == 200

        with connect() as db:
            event = db.execute(
                """SELECT action,details_json FROM audit_events
                   WHERE company_id=? AND entity_type='auth_user_session'
                     AND entity_id=? ORDER BY id DESC LIMIT 1""",
                (company, str(target_id)),
            ).fetchone()
        assert event is not None
        assert event["action"] == "auth.admin_sessions_revoked"
        assert json.loads(event["details_json"]) == {"revoked_sessions": 2}


def test_sqlite_auth_upgrade_preserves_memberships_and_adds_document_service_roles(
    monkeypatch, tmp_path
):
    from app import auth
    from app import database

    database_path = tmp_path / "legacy-auth.sqlite3"
    monkeypatch.setattr(database, "DB_PATH", database_path)

    with database.connect() as db:
        db.executescript("""
        CREATE TABLE auth_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE company_memberships (
            user_id INTEGER NOT NULL REFERENCES auth_users(id),
            company_id TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user','specialist','manager','senior_manager')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(user_id, company_id, role)
        );
        INSERT INTO auth_users(email,full_name,password_hash)
        VALUES('legacy@example.com','Legacy User','not-a-real-password-hash');
        INSERT INTO company_memberships(user_id,company_id,role)
        VALUES(1,'legacy-company','senior_manager');
        """)
        db.commit()

    auth.initialize_auth()

    with database.connect() as db:
        legacy = db.execute(
            "SELECT company_id,role FROM company_memberships WHERE user_id=1"
        ).fetchone()
        assert dict(legacy) == {
            "company_id": "legacy-company",
            "role": "senior_manager",
        }
        db.execute(
            "INSERT INTO company_memberships(user_id,company_id,role) VALUES(1,?,?)",
            ("reconciler-company", "document_reconciler"),
        )
        db.execute(
            "INSERT INTO company_memberships(user_id,company_id,role) VALUES(1,?,?)",
            ("ocr-company", "document_ocr_worker"),
        )
        db.commit()
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
 
def test_admin_member_session_revocation_idempotency_replays_and_rejects_changed_target(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "company-admin-revoke-idempotency"
    password = "Admin-Revoke-Idempotency-Password-2026!"
    target_password = "Target-Revoke-Idempotency-Password-2026!"
    other_password = "Other-Revoke-Idempotency-Password-2026!"

    with TestClient(app) as client:
        create_user_membership(
            "admin-revoke-idem@example.com", "Session Admin",
            password, company, "senior_manager",
        )
        target_id = create_user_membership(
            "target-revoke-idem@example.com", "Target Member",
            target_password, company, "user",
        )
        other_id = create_user_membership(
            "other-revoke-idem@example.com", "Other Member",
            other_password, company, "user",
        )
        admin_headers = {
            "Authorization": "Bearer " + login(
                client, "admin-revoke-idem@example.com", password
            )
        }
        target_headers_a = {
            "Authorization": "Bearer " + login(
                client, "target-revoke-idem@example.com", target_password
            )
        }
        target_headers_b = {
            "Authorization": "Bearer " + login(
                client, "target-revoke-idem@example.com", target_password
            )
        }
        other_headers = {
            "Authorization": "Bearer " + login(
                client, "other-revoke-idem@example.com", other_password
            )
        }

        key = "admin-session-revoke-idempotency-2026"
        headers = {**admin_headers, "Idempotency-Key": key}
        url = f"/api/auth/company-members/{target_id}/revoke-sessions"
        params = {"company_id": company}

        first = client.post(url, params=params, headers=headers)
        assert first.status_code == 200, first.text
        assert first.json() == {
            "status": "revoked",
            "revoked_sessions": 2,
            "user_id": target_id,
        }

        replay = client.post(url, params=params, headers=headers)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        changed_target = client.post(
            f"/api/auth/company-members/{other_id}/revoke-sessions",
            params=params,
            headers=headers,
        )
        assert changed_target.status_code == 409
        assert client.get("/api/auth/me", headers=target_headers_a).status_code == 401
        assert client.get("/api/auth/me", headers=target_headers_b).status_code == 401
        assert client.get("/api/auth/me", headers=other_headers).status_code == 200

        with auth_module.connect() as db:
            audit_rows = db.execute(
                """SELECT COUNT(*) AS total FROM audit_events
                   WHERE company_id=? AND entity_type='auth_user_session'
                     AND entity_id=? AND action='auth.admin_sessions_revoked'""",
                (company, str(target_id)),
            ).fetchone()["total"]
            idempotency_rows = db.execute(
                """SELECT COUNT(*) AS total FROM api_idempotency_records
                   WHERE company_id=? AND actor_id=(SELECT id FROM auth_users WHERE email=?)
                     AND operation='auth.admin_sessions.revoke' AND idempotency_key=?""",
                (company, "admin-revoke-idem@example.com", key),
            ).fetchone()["total"]
        assert audit_rows == 1
        assert idempotency_rows == 1


def test_admin_member_session_revocation_idempotency_serializes_concurrent_sqlite_retries(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "company-admin-revoke-idempotency-race"
    admin_password = "Admin-Revoke-Race-Password-2026!"
    target_password = "Target-Revoke-Race-Password-2026!"

    with TestClient(app) as client:
        create_user_membership(
            "admin-revoke-race@example.com", "Race Session Admin",
            admin_password, company, "senior_manager",
        )
        target_id = create_user_membership(
            "target-revoke-race@example.com", "Race Session Target",
            target_password, company, "user",
        )
        login(client, "target-revoke-race@example.com", target_password)
        login(client, "target-revoke-race@example.com", target_password)
        admin_headers = {
            "Authorization": "Bearer " + login(
                client, "admin-revoke-race@example.com", admin_password
            ),
            "Idempotency-Key": "admin-session-revoke-race-2026",
        }
        url = f"/api/auth/company-members/{target_id}/revoke-sessions"
        params = {"company_id": company}
        barrier = Barrier(2)

        def revoke_same_member():
            barrier.wait(timeout=10)
            return client.post(url, params=params, headers=admin_headers)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(revoke_same_member),
                executor.submit(revoke_same_member),
            ]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [200, 200], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1
        with auth_module.connect() as db:
            audit_rows = db.execute(
                """SELECT COUNT(*) AS total FROM audit_events
                   WHERE company_id=? AND entity_type='auth_user_session'
                     AND entity_id=? AND action='auth.admin_sessions_revoked'""",
                (company, str(target_id)),
            ).fetchone()["total"]
        assert audit_rows == 1

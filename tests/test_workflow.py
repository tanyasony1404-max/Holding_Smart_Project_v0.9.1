import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import DB_PATH, connect, initialize
from app.workflow import initialize_workflow


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def test_template_to_contract_requires_independent_company_publication():
    with TestClient(app) as client:
        template = client.post("/api/templates", json={
            "company_id": "co-1", "code": "NDA", "name": "محرمانگی",
            "body": "متن پایه محرمانگی", "category": "محرمانگی", "scope": "company"
        })
        assert template.status_code == 201
        assert template.json()["current_version_status"] == "DRAFT"
        assert template.json()["is_official"] == 0
        assert template.json()["published_version"] is None

        payload = {
            "company_id": "co-1", "contract_number": "NDA-001",
            "title": "توافق محرمانگی", "created_by": "dev-user"
        }
        blocked = client.post(
            f"/api/templates/{template.json()['id']}/contracts", json=payload
        )
        assert blocked.status_code == 409

        submitted = client.post(
            f"/api/templates/{template.json()['id']}/submit?company_id=co-1"
        )
        assert submitted.status_code == 200
        assert submitted.json()["current_version_status"] == "REVIEW"

        approved = client.post(
            f"/api/templates/{template.json()['id']}/approve?company_id=co-1"
        )
        assert approved.status_code == 200
        assert approved.json()["current_version_status"] == "APPROVED"

        published = client.post(
            f"/api/templates/{template.json()['id']}/publish?company_id=co-1"
        )
        assert published.status_code == 200
        assert published.json()["current_version_status"] == "PUBLISHED"
        assert published.json()["is_official"] == 1
        assert published.json()["published_version"] == 1

        contract = client.post(
            f"/api/templates/{template.json()['id']}/contracts", json=payload
        )
        assert contract.status_code == 201
        cid = contract.json()["id"]
        assert contract.json()["source_template_id"] == template.json()["id"]
        assert contract.json()["source_template_version"] == 1
        versions = client.get(f"/api/contracts/{cid}/versions?company_id=co-1").json()
        assert len(versions) == 1
        assert versions[0]["body_snapshot"] == "متن پایه محرمانگی"

        assert client.post(f"/api/contracts/{cid}/submit?company_id=co-1").status_code == 200

        for stage in ("legal", "finance", "executive"):
            result = client.post(f"/api/contracts/{cid}/approvals?company_id=co-1", json={
                "stage": stage, "approver_id": f"{stage}-user",
                "decision": "approved", "comment": "بررسی شد"
            })
            assert result.status_code == 200
        assert result.json()["status"] == "approved"
        archived = client.post(f"/api/contracts/{cid}/transition?target=archived&company_id=co-1")
        assert archived.status_code == 200
        assert client.post(f"/api/contracts/{cid}/versions?company_id=co-1", json={
            "title": "نسخه بعدی", "body": "تغییر", "created_by": "dev-user"
        }).status_code == 409


def test_approval_order_is_enforced():
    with TestClient(app) as client:
        item = client.post("/api/contracts", json={
            "company_id": "co-2", "contract_number": "C-1", "title": "قرارداد"
        }).json()
        assert client.post(f"/api/contracts/{item['id']}/submit?company_id=co-2").status_code == 200
        response = client.post(f"/api/contracts/{item['id']}/approvals?company_id=co-2", json={
            "stage": "finance", "approver_id": "f1", "decision": "approved"
        })
        assert response.status_code == 409


def test_rejection_requires_new_version_before_resubmission():
    with TestClient(app) as client:
        item = client.post("/api/contracts", json={
            "company_id": "co-3", "contract_number": "C-REJ", "title": "قرارداد قابل اصلاح"
        }).json()
        cid = item["id"]
        assert client.post(f"/api/contracts/{cid}/submit?company_id=co-3").status_code == 200
        rejected = client.post(f"/api/contracts/{cid}/approvals?company_id=co-3", json={
            "stage": "legal", "approver_id": "legal-reviewer", "decision": "rejected",
            "comment": "نیازمند اصلاح"
        })
        assert rejected.status_code == 200
        assert client.post(f"/api/contracts/{cid}/submit?company_id=co-3").status_code == 409
        version = client.post(f"/api/contracts/{cid}/versions?company_id=co-3", json={
            "title": "نسخه اصلاح‌شده", "body": "متن اصلاح‌شده", "created_by": "author"
        })
        assert version.status_code == 201
        assert client.post(f"/api/contracts/{cid}/submit?company_id=co-3").status_code == 200


def test_contract_templates_are_categorized_and_filterable():
    with TestClient(app) as client:
        general = client.post("/api/templates", json={
            "company_id": "co-categories", "code": "GEN-1", "name": "الگوی عمومی",
            "body": "متن عمومی"
        })
        assert general.status_code == 201
        assert general.json()["category"] == "عمومی"

        services = client.post("/api/templates", json={
            "company_id": "co-categories", "code": "SERV-1", "name": "قرارداد خدمات",
            "body": "متن خدمات", "category": "خدمات", "scope": "company"
        })
        assert services.status_code == 201
        assert services.json()["category"] == "خدمات"
        assert services.json()["is_official"] == 0
        assert services.json()["current_version_status"] == "DRAFT"

        forged_official = client.post("/api/templates", json={
            "company_id": "co-categories", "code": "FORGED", "name": "الگوی متظاهر رسمی",
            "body": "نباید ایجاد شود", "is_official": True
        })
        assert forged_official.status_code == 422

        procurement = client.post("/api/templates", json={
            "company_id": "co-categories", "code": "SUP-1", "name": "تأمین کالا",
            "body": "متن تأمین", "category": "تأمین کالا"
        })
        assert procurement.status_code == 201

        all_templates = client.get("/api/templates?company_id=co-categories")
        assert all_templates.status_code == 200
        assert len(all_templates.json()) == 3
        assert [row["category"] for row in all_templates.json()] == ["تأمین کالا", "خدمات", "عمومی"]

        filtered = client.get("/api/templates?company_id=co-categories&category=%D8%AE%D8%AF%D9%85%D8%A7%D8%AA")
        assert filtered.status_code == 200
        assert [row["id"] for row in filtered.json()] == [services.json()["id"]]

        other_company = client.get("/api/templates?company_id=another-company&category=%D8%AE%D8%AF%D9%85%D8%A7%D8%AA")
        assert other_company.status_code == 200
        assert other_company.json() == []


def test_existing_sqlite_template_table_receives_default_category():
    initialize()
    with connect() as db:
        db.execute("""CREATE TABLE contract_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            body TEXT NOT NULL,
            is_official INTEGER NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, code)
        )""")
        db.execute(
            "INSERT INTO contract_templates(company_id,code,name,body) VALUES(?,?,?,?)",
            ("co-legacy", "OLD-1", "الگوی قدیمی", "متن قبلی"),
        )

    initialize_workflow()

    with connect() as db:
        row = db.execute(
            "SELECT category FROM contract_templates WHERE company_id=? AND code=?",
            ("co-legacy", "OLD-1"),
        ).fetchone()
        assert row["category"] == "عمومی"



def test_template_revision_keeps_published_version_immutable_and_usable():
    with TestClient(app) as client:
        created = client.post("/api/templates", json={
            "company_id": "co-template-revision", "code": "SRV-REV",
            "name": "قالب خدمات نسخه اول", "body": "متن نسخه اول"
        })
        assert created.status_code == 201
        template_id = created.json()["id"]
        assert client.post(f"/api/templates/{template_id}/submit?company_id=co-template-revision").status_code == 200
        assert client.post(f"/api/templates/{template_id}/approve?company_id=co-template-revision").status_code == 200
        assert client.post(f"/api/templates/{template_id}/publish?company_id=co-template-revision").status_code == 200

        created_contract = client.post(f"/api/templates/{template_id}/contracts", json={
            "company_id": "co-template-revision", "contract_number": "REV-001",
            "title": "قرارداد بر پایه نسخه اول", "created_by": "operator"
        })
        assert created_contract.status_code == 201
        first_contract_id = created_contract.json()["id"]
        assert created_contract.json()["source_template_version"] == 1

        revision = client.post(
            f"/api/templates/{template_id}/revisions?company_id=co-template-revision",
            json={"name": "قالب خدمات نسخه دوم", "body": "متن نسخه دوم", "category": "خدمات"},
        )
        assert revision.status_code == 201
        assert revision.json()["version_number"] == 2
        assert revision.json()["status"] == "DRAFT"

        current = client.get("/api/templates?company_id=co-template-revision").json()[0]
        assert current["current_version"] == 2
        assert current["published_version"] == 1
        assert current["current_version_status"] == "DRAFT"

        second_contract = client.post(f"/api/templates/{template_id}/contracts", json={
            "company_id": "co-template-revision", "contract_number": "REV-002",
            "title": "قرارداد همچنان بر پایه نسخه منتشرشده اول", "created_by": "operator"
        })
        assert second_contract.status_code == 201
        assert second_contract.json()["source_template_version"] == 1
        first_snapshot = client.get(
            f"/api/contracts/{first_contract_id}/versions?company_id=co-template-revision"
        ).json()[0]
        assert first_snapshot["body_snapshot"] == "متن نسخه اول"

        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE contract_template_versions SET body_snapshot=? WHERE template_id=? AND version_number=1",
                    ("متن دستکاری شده", template_id),
                )
        still_first = client.get(
            f"/api/contracts/{first_contract_id}/versions?company_id=co-template-revision"
        ).json()[0]
        assert still_first["body_snapshot"] == "متن نسخه اول"

        assert client.post(f"/api/templates/{template_id}/submit?company_id=co-template-revision").status_code == 200
        assert client.post(f"/api/templates/{template_id}/approve?company_id=co-template-revision").status_code == 200
        published_v2 = client.post(f"/api/templates/{template_id}/publish?company_id=co-template-revision")
        assert published_v2.status_code == 200
        assert published_v2.json()["published_version"] == 2
        latest_contract = client.post(f"/api/templates/{template_id}/contracts", json={
            "company_id": "co-template-revision", "contract_number": "REV-003",
            "title": "قرارداد بر پایه نسخه دوم", "created_by": "operator"
        })
        assert latest_contract.status_code == 201
        assert latest_contract.json()["source_template_version"] == 2


def test_personal_template_is_private_and_owner_published_only(monkeypatch):
    from app.auth import create_user_membership

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        alice_id = create_user_membership(
            "alice-template@example.com", "Alice Template", "Alice-Template-Password-2026",
            "co-personal", "specialist"
        )
        create_user_membership(
            "bob-template@example.com", "Bob Template", "Bob-Template-Password-2026",
            "co-personal", "specialist"
        )
        alice_login = client.post("/api/auth/login", json={
            "email": "alice-template@example.com", "password": "Alice-Template-Password-2026"
        })
        bob_login = client.post("/api/auth/login", json={
            "email": "bob-template@example.com", "password": "Bob-Template-Password-2026"
        })
        assert alice_login.status_code == 200
        assert bob_login.status_code == 200
        alice_headers = {"Authorization": "Bearer " + alice_login.json()["access_token"]}
        bob_headers = {"Authorization": "Bearer " + bob_login.json()["access_token"]}

        created = client.post("/api/templates", headers=alice_headers, json={
            "company_id": "co-personal", "code": "ALICE-PRIVATE",
            "name": "قالب شخصی آلیس", "body": "متن خصوصی",
            "scope": "personal"
        })
        assert created.status_code == 201
        template_id = created.json()["id"]
        assert created.json()["is_official"] == 0
        assert created.json()["scope"] == "personal"

        alice_templates = client.get(
            "/api/templates?company_id=co-personal", headers=alice_headers
        ).json()
        bob_templates = client.get(
            "/api/templates?company_id=co-personal", headers=bob_headers
        ).json()
        assert any(row["id"] == template_id for row in alice_templates)
        assert all(row["id"] != template_id for row in bob_templates)

        forbidden = client.post(
            f"/api/templates/{template_id}/publish?company_id=co-personal",
            headers=bob_headers,
        )
        assert forbidden.status_code == 404
        published = client.post(
            f"/api/templates/{template_id}/publish?company_id=co-personal",
            headers=alice_headers,
        )
        assert published.status_code == 200
        assert published.json()["is_official"] == 0

        hidden_from_bob = client.post(
            f"/api/templates/{template_id}/contracts",
            headers=bob_headers,
            json={"company_id":"co-personal","contract_number":"BOB-1",
                  "title":"نباید ساخته شود","created_by":"bob"}
        )
        assert hidden_from_bob.status_code == 404


def test_existing_sqlite_template_table_receives_unpublished_legacy_version():
    initialize()
    with connect() as db:
        db.execute("""CREATE TABLE contract_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            body TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'عمومی',
            is_official INTEGER NOT NULL DEFAULT 1,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, code)
        )""")
        db.execute(
            "INSERT INTO contract_templates(company_id,code,name,body,is_official) VALUES(?,?,?,?,1)",
            ("co-legacy", "OLD-1", "الگوی قدیمی", "متن قبلی"),
        )

    initialize_workflow()

    with connect() as db:
        row = db.execute(
            """SELECT t.category,t.is_official,t.scope,t.current_version,t.published_version,
                      v.status,v.body_snapshot
               FROM contract_templates t
               JOIN contract_template_versions v ON v.template_id=t.id
               WHERE t.company_id=? AND t.code=?""",
            ("co-legacy", "OLD-1"),
        ).fetchone()
        assert row["category"] == "عمومی"
        assert row["is_official"] == 0
        assert row["scope"] == "company"
        assert row["current_version"] == 1
        assert row["published_version"] is None
        assert row["status"] == "DRAFT"
        assert row["body_snapshot"] == "متن قبلی"



def test_template_version_state_and_family_constraints_are_database_enforced():
    with TestClient(app) as client:
        template = client.post("/api/templates", json={
            "company_id": "co-db-guards", "code": "DB-GUARD",
            "name": "قالب کنترل پایگاه", "body": "متن کنترل"
        })
        assert template.status_code == 201
        template_id = template.json()["id"]
        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE contract_templates SET scope='personal' WHERE id=?",
                    (template_id,),
                )
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE contract_templates SET published_version=1 WHERE id=?",
                    (template_id,),
                )

        assert client.post(
            f"/api/templates/{template_id}/submit?company_id=co-db-guards"
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template_id}/approve?company_id=co-db-guards"
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template_id}/publish?company_id=co-db-guards"
        ).status_code == 200

        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    """UPDATE contract_template_versions SET status='DRAFT'
                       WHERE template_id=? AND version_number=1""",
                    (template_id,),
                )
            with pytest.raises(Exception):
                db.execute(
                    "DELETE FROM contract_template_versions WHERE template_id=?",
                    (template_id,),
                )

        revision = client.post(
            f"/api/templates/{template_id}/revisions?company_id=co-db-guards",
            json={"name":"نسخه بعدی","body":"متن جدید","category":"عمومی"},
        )
        assert revision.status_code == 201


def test_republishing_retires_previous_published_version_in_history():
    with TestClient(app) as client:
        template = client.post("/api/templates", json={
            "company_id":"co-republish","code":"REP-1",
            "name":"قالب نسخه یک","body":"متن نسخه یک"
        }).json()
        template_id = template["id"]
        for action in ("submit","approve","publish"):
            assert client.post(
                f"/api/templates/{template_id}/{action}?company_id=co-republish"
            ).status_code == 200

        revision = client.post(
            f"/api/templates/{template_id}/revisions?company_id=co-republish",
            json={"name":"قالب نسخه دو","body":"متن نسخه دو","category":"خدمات"}
        )
        assert revision.status_code == 201
        for action in ("submit","approve","publish"):
            assert client.post(
                f"/api/templates/{template_id}/{action}?company_id=co-republish"
            ).status_code == 200

        history = client.get(
            f"/api/templates/{template_id}/versions?company_id=co-republish"
        ).json()
        assert [(v["version_number"],v["status"]) for v in history] == [
            (2,"PUBLISHED"),(1,"RETIRED")
        ]
        assert client.get("/api/templates?company_id=co-republish").json()[0]["published_version"] == 2



def test_template_version_state_and_family_constraints_are_database_enforced():
    with TestClient(app) as client:
        template = client.post("/api/templates", json={
            "company_id": "co-db-guards", "code": "DB-GUARD",
            "name": "قالب کنترل پایگاه", "body": "متن کنترل"
        })
        assert template.status_code == 201
        template_id = template.json()["id"]
        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE contract_templates SET scope='personal' WHERE id=?",
                    (template_id,),
                )
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE contract_templates SET published_version=1 WHERE id=?",
                    (template_id,),
                )

        assert client.post(
            f"/api/templates/{template_id}/submit?company_id=co-db-guards"
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template_id}/approve?company_id=co-db-guards"
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template_id}/publish?company_id=co-db-guards"
        ).status_code == 200

        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    """UPDATE contract_template_versions SET status='DRAFT'
                       WHERE template_id=? AND version_number=1""",
                    (template_id,),
                )
            with pytest.raises(Exception):
                db.execute(
                    "DELETE FROM contract_template_versions WHERE template_id=?",
                    (template_id,),
                )

        revision = client.post(
            f"/api/templates/{template_id}/revisions?company_id=co-db-guards",
            json={"name":"نسخه بعدی","body":"متن جدید","category":"عمومی"},
        )
        assert revision.status_code == 201


def test_republishing_retires_previous_version_and_family_retirement_preserves_history():
    with TestClient(app) as client:
        template = client.post("/api/templates", json={
            "company_id":"co-republish","code":"REP-1",
            "name":"قالب نسخه یک","body":"متن نسخه یک"
        }).json()
        template_id = template["id"]
        for action in ("submit","approve","publish"):
            assert client.post(
                f"/api/templates/{template_id}/{action}?company_id=co-republish"
            ).status_code == 200

        revision = client.post(
            f"/api/templates/{template_id}/revisions?company_id=co-republish",
            json={"name":"قالب نسخه دو","body":"متن نسخه دو","category":"خدمات"}
        )
        assert revision.status_code == 201
        for action in ("submit","approve","publish"):
            assert client.post(
                f"/api/templates/{template_id}/{action}?company_id=co-republish"
            ).status_code == 200

        history = client.get(
            f"/api/templates/{template_id}/versions?company_id=co-republish"
        ).json()
        assert [(v["version_number"],v["status"]) for v in history] == [
            (2,"PUBLISHED"),(1,"RETIRED")
        ]
        assert client.get("/api/templates?company_id=co-republish").json()[0]["published_version"] == 2

        retired = client.post(
            f"/api/templates/{template_id}/retire?company_id=co-republish"
        )
        assert retired.status_code == 200
        assert retired.json()["retired"] is True
        assert client.get("/api/templates?company_id=co-republish").json() == []
        retired_history = client.get(
            f"/api/templates/{template_id}/versions?company_id=co-republish"
        )
        assert retired_history.status_code == 200
        assert [(v["version_number"],v["status"]) for v in retired_history.json()] == [
            (2,"RETIRED"),(1,"RETIRED")
        ]
        retired_create = client.post(
            f"/api/templates/{template_id}/contracts",
            json={"company_id":"co-republish","contract_number":"REP-RETIRED",
                  "title":"نباید ایجاد شود","created_by":"operator"}
        )
        assert retired_create.status_code == 404

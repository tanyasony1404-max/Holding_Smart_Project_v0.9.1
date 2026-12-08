from fastapi.testclient import TestClient
from app.main import app
from app.database import DB_PATH, connect, initialize
from app.workflow import initialize_workflow


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def test_template_to_contract_and_sequential_approval():
    with TestClient(app) as client:
        template = client.post("/api/templates", json={
            "company_id": "co-1", "code": "NDA", "name": "محرمانگی",
            "body": "متن پایه محرمانگی", "is_official": True
        })
        assert template.status_code == 201
        contract = client.post(f"/api/templates/{template.json()['id']}/contracts", json={
            "company_id": "co-1", "contract_number": "NDA-001",
            "title": "توافق محرمانگی", "created_by": "dev-user"
        })
        assert contract.status_code == 201
        cid = contract.json()["id"]
        assert len(client.get(f"/api/contracts/{cid}/versions?company_id=co-1").json()) == 1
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
            "body": "متن خدمات", "category": "خدمات", "is_official": True
        })
        assert services.status_code == 201
        assert services.json()["category"] == "خدمات"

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

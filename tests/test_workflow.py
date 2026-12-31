import base64
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.auth import create_user_membership
from app.database import DB_PATH, connect, initialize
from app.workflow import initialize_workflow


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def test_template_to_contract_requires_independent_company_publication(monkeypatch, tmp_path):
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
        readiness_url = f"/api/contracts/{cid}/archive-readiness?company_id=co-1"

        # Draft contracts cannot be archived: readiness explains every business gate.
        readiness = client.get(readiness_url)
        assert readiness.status_code == 200, readiness.text
        assert readiness.json()["ready"] is False
        assert {item["code"] for item in readiness.json()["blockers"]} >= {
            "contract_not_approved",
            "approved_version_not_current",
            "signature_evidence_missing",
        }

        assert contract.json()["source_template_id"] == template.json()["id"]
        assert contract.json()["source_template_version"] == 1
        versions = client.get(f"/api/contracts/{cid}/versions?company_id=co-1").json()
        assert len(versions) == 1
        assert versions[0]["body_snapshot"] == "متن پایه محرمانگی"

        assert client.post(f"/api/contracts/{cid}/submit?company_id=co-1").status_code == 200
        readiness = client.get(readiness_url).json()
        assert readiness["ready"] is False
        assert "contract_not_approved" in {item["code"] for item in readiness["blockers"]}

        for stage in ("legal", "finance", "executive"):
            result = client.post(f"/api/contracts/{cid}/approvals?company_id=co-1", json={
                "stage": stage, "approver_id": f"{stage}-user",
                "decision": "approved", "comment": "بررسی شد"
            })
            assert result.status_code == 200
            readiness = client.get(readiness_url)
            assert readiness.status_code == 200, readiness.text
            assert readiness.json()["ready"] is False
            if stage != "executive":
                assert "contract_not_approved" in {
                    item["code"] for item in readiness.json()["blockers"]
                }
            else:
                assert readiness.json()["lifecycle_status"] == "approved"
                assert "contract_not_approved" not in {
                    item["code"] for item in readiness.json()["blockers"]
                }
                assert "signature_evidence_missing" in {
                    item["code"] for item in readiness.json()["blockers"]
                }

        assert result.json()["status"] == "approved"
        document_key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
        monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", document_key)
        monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "workflow-documents"))
        uploaded = client.post(
            f"/api/contracts/{cid}/documents?company_id=co-1",
            files={"file": ("signed-copy.pdf", b"%PDF-1.7\\nWorkflow signed contract\\n", "application/pdf")},
        )
        assert uploaded.status_code == 201, uploaded.text
        evidence = client.post(
            f"/api/contracts/{cid}/signatures?company_id=co-1",
            json={
                "signer_name": "نماینده طرف قرارداد",
                "signer_capacity": "نماینده مجاز",
                "authority_reference": "مرجع اختیار آزمون",
                "signing_method": "manual",
                "signed_at": datetime.now(timezone.utc).isoformat(),
                "evidence_document_id": uploaded.json()["id"],
            },
        )
        assert evidence.status_code == 201, evidence.text
        readiness = client.get(readiness_url)
        assert readiness.status_code == 200, readiness.text
        assert readiness.json()["ready"] is False
        assert readiness.json()["signature_count"] == 1
        assert readiness.json()["pending_count"] == 1
        assert "signature_review_pending" in {
            item["code"] for item in readiness.json()["blockers"]
        }

        reviewer_email = "workflow-reviewer@example.com"
        create_user_membership(
            reviewer_email, "Workflow Reviewer", "Workflow-Reviewer-Password-2026",
            "co-1", "manager"
        )
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": "Workflow-Reviewer-Password-2026"
        })
        assert login.status_code == 200, login.text
        reviewed = client.post(
            f"/api/contracts/{cid}/signatures/{evidence.json()['id']}/review?company_id=co-1",
            headers={"Authorization": "Bearer " + login.json()["access_token"]},
            json={"decision": "accepted", "review_note": "فایل امضاشده و نسخه تأییدشده تطبیق داده شد"},
        )
        assert reviewed.status_code == 200, reviewed.text
        assert reviewed.json()["review_status"] == "accepted"

        readiness = client.get(readiness_url)
        assert readiness.status_code == 200, readiness.text
        assert readiness.json()["ready"] is True
        assert readiness.json()["blockers"] == []
        assert readiness.json()["signature_count"] == 1
        assert readiness.json()["accepted_count"] == 1
        assert readiness.json()["pending_count"] == 0
        assert readiness.json()["rejected_count"] == 0

        archived = client.post(f"/api/contracts/{cid}/transition?target=archived&company_id=co-1")
        assert archived.status_code == 200
        assert archived.json()["status"] == "approved"
        assert archived.json()["archive_status"] == "archived"
        archived_readiness = client.get(readiness_url)
        assert archived_readiness.status_code == 200, archived_readiness.text
        assert archived_readiness.json()["ready"] is False
        assert "already_archived" in {
            item["code"] for item in archived_readiness.json()["blockers"]
        }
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


def test_ordinary_members_only_receive_published_template_snapshots(monkeypatch):
    from app.auth import create_user_membership

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "catalog-author@example.com", "Catalog Author",
            "Catalog-Author-Password-2026", "co-catalog-visibility", "specialist"
        )
        create_user_membership(
            "catalog-manager@example.com", "Catalog Manager",
            "Catalog-Manager-Password-2026", "co-catalog-visibility", "manager"
        )
        create_user_membership(
            "catalog-publisher@example.com", "Catalog Publisher",
            "Catalog-Publisher-Password-2026", "co-catalog-visibility", "senior_manager"
        )
        create_user_membership(
            "catalog-reader@example.com", "Catalog Reader",
            "Catalog-Reader-Password-2026", "co-catalog-visibility", "user"
        )

        def login(email, password):
            response = client.post("/api/auth/login", json={"email": email, "password": password})
            assert response.status_code == 200
            return {"Authorization": "Bearer " + response.json()["access_token"]}

        author = login("catalog-author@example.com", "Catalog-Author-Password-2026")
        manager = login("catalog-manager@example.com", "Catalog-Manager-Password-2026")
        publisher = login("catalog-publisher@example.com", "Catalog-Publisher-Password-2026")
        reader = login("catalog-reader@example.com", "Catalog-Reader-Password-2026")

        published = client.post("/api/templates", headers=author, json={
            "company_id": "co-catalog-visibility", "code": "POLICY-001",
            "name": "الگوی منتشرشده نسخه اول", "body": "متن عمومی نسخه اول",
            "category": "خدمات", "scope": "company"
        })
        assert published.status_code == 201
        template_id = published.json()["id"]
        assert client.post(
            f"/api/templates/{template_id}/submit?company_id=co-catalog-visibility",
            headers=author
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template_id}/approve?company_id=co-catalog-visibility",
            headers=manager
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template_id}/publish?company_id=co-catalog-visibility",
            headers=publisher
        ).status_code == 200

        revision = client.post(
            f"/api/templates/{template_id}/revisions?company_id=co-catalog-visibility",
            headers=author,
            json={"name": "پیش‌نویس نسخه دوم", "body": "متن محرمانه پیش‌نویس دوم", "category": "داخلی"}
        )
        assert revision.status_code == 201

        unpublished = client.post("/api/templates", headers=author, json={
            "company_id": "co-catalog-visibility", "code": "DRAFT-ONLY",
            "name": "الگوی منتشرنشده", "body": "محتوای منتشرنشده",
            "category": "داخلی", "scope": "company"
        })
        assert unpublished.status_code == 201

        reader_rows = client.get(
            "/api/templates?company_id=co-catalog-visibility", headers=reader
        )
        assert reader_rows.status_code == 200
        assert len(reader_rows.json()) == 1
        visible = reader_rows.json()[0]
        assert visible["id"] == template_id
        assert visible["name"] == "الگوی منتشرشده نسخه اول"
        assert visible["body"] == "متن عمومی نسخه اول"
        assert visible["category"] == "خدمات"
        assert visible["current_version"] == 1
        assert visible["current_version_status"] == "PUBLISHED"
        assert "متن محرمانه پیش‌نویس دوم" not in reader_rows.text
        assert "محتوای منتشرنشده" not in reader_rows.text

        specialist_rows = client.get(
            "/api/templates?company_id=co-catalog-visibility", headers=author
        )
        assert specialist_rows.status_code == 200
        specialist_by_id = {row["id"]: row for row in specialist_rows.json()}
        assert specialist_by_id[template_id]["body"] == "متن محرمانه پیش‌نویس دوم"
        assert specialist_by_id[template_id]["current_version_status"] == "DRAFT"
        assert any(row["id"] == unpublished.json()["id"] for row in specialist_rows.json())

        published_category = client.get(
            "/api/templates?company_id=co-catalog-visibility&category=%D8%AE%D8%AF%D9%85%D8%A7%D8%AA",
            headers=reader
        )
        assert published_category.status_code == 200
        assert [row["id"] for row in published_category.json()] == [template_id]

        # The public snapshot body remains available for safe amendment prefill,
        # while latest draft metadata and authorship are hidden from ordinary users.
        assert visible["published_body"] == "متن عمومی نسخه اول"
        assert visible["approved_by"] is None
        assert visible["published_by"] is None

        reader_history = client.get(
            f"/api/templates/{template_id}/versions?company_id=co-catalog-visibility",
            headers=reader,
        )
        assert reader_history.status_code == 200
        assert [row["version_number"] for row in reader_history.json()] == [1]
        assert reader_history.json()[0]["status"] == "PUBLISHED"
        assert "پیش‌نویس نسخه دوم" not in reader_history.text

        specialist_history = client.get(
            f"/api/templates/{template_id}/versions?company_id=co-catalog-visibility",
            headers=author,
        )
        assert specialist_history.status_code == 200
        assert {row["version_number"]: row["status"] for row in specialist_history.json()} == {
            2: "DRAFT",
            1: "PUBLISHED",
        }

        reader_unpublished_category = client.get(
            "/api/templates?company_id=co-catalog-visibility&category=%D8%AF%D8%A7%D8%AE%D9%84%DB%8C",
            headers=reader,
        )
        assert reader_unpublished_category.status_code == 200
        assert reader_unpublished_category.json() == []



def test_contract_approval_history_is_append_only():
    company = "approval-history-immutable"

    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "APPROVAL-IMMUTABLE-001",
            "title": "قرارداد با سابقه تأیید غیرقابل‌تغییر",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]

        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}"
        )
        assert submitted.status_code == 200, submitted.text

        approval = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            json={
                "stage": "legal",
                "approver_id": "legal-reviewer",
                "decision": "approved",
                "comment": "نظر اولیه بازبین حقوقی",
            },
        )
        assert approval.status_code == 200, approval.text

        with connect() as db:
            with pytest.raises(Exception, match="contract approval history is immutable"):
                db.execute(
                    "UPDATE contract_approvals SET comment=? WHERE contract_id=?",
                    ("نظر دستکاری‌شده", contract_id),
                )

        with connect() as db:
            with pytest.raises(Exception, match="contract approval history is immutable"):
                db.execute(
                    "DELETE FROM contract_approvals WHERE contract_id=?",
                    (contract_id,),
                )

        history = client.get(
            f"/api/contracts/{contract_id}/approvals?company_id={company}"
        )
        assert history.status_code == 200, history.text
        assert len(history.json()) == 1
        assert history.json()[0]["comment"] == "نظر اولیه بازبین حقوقی"

 

def test_contract_version_creation_idempotency_replays_original_after_newer_version():
    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": "co-version-idempotency",
            "contract_number": "VERSION-IDEM-001",
            "title": "قرارداد پایه",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        url = f"/api/contracts/{contract_id}/versions?company_id=co-version-idempotency"
        original_payload = {
            "title": "نسخه دوم", "body": "متن کامل نسخه دوم قرارداد",
            "created_by": "version-author",
        }
        headers = {"Idempotency-Key": "contract-version-idempotency-0001"}

        created = client.post(url, headers=headers, json=original_payload)
        assert created.status_code == 201, created.text
        assert created.json()["version_number"] == 2

        replayed = client.post(url, headers=headers, json=original_payload)
        assert replayed.status_code == 201, replayed.text
        assert replayed.headers.get("idempotency-replayed") == "true"
        assert replayed.json() == created.json()

        mismatch = client.post(url, headers=headers, json={**original_payload, "body": "متن متفاوت"})
        assert mismatch.status_code == 409, mismatch.text

        newer = client.post(
            url, headers={"Idempotency-Key": "contract-version-idempotency-0002"},
            json={"title": "نسخه سوم", "body": "متن نسخه سوم", "created_by": "version-author"},
        )
        assert newer.status_code == 201, newer.text
        assert newer.json()["version_number"] == 3

        replay_after_newer = client.post(url, headers=headers, json=original_payload)
        assert replay_after_newer.status_code == 201, replay_after_newer.text
        assert replay_after_newer.headers.get("idempotency-replayed") == "true"
        assert replay_after_newer.json() == created.json()

        versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id=co-version-idempotency"
        )
        assert versions.status_code == 200, versions.text
        assert [row["version_number"] for row in versions.json()] == [3, 2, 1]

        from app.database import connect
        with connect() as db:
            total = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract' AND entity_id=? AND action='contract.version_created'",
                ("co-version-idempotency", str(contract_id)),
            ).fetchone()["total"]
        assert total == 2


def test_contract_submission_idempotency_replays_and_rejects_key_reuse_for_another_contract():
    with TestClient(app) as client:
        first = client.post("/api/contracts", json={
            "company_id": "co-submit-idem", "contract_number": "SUB-IDEM-1",
            "title": "قرارداد ارسال تکرارناپذیر اول"
        }).json()
        second = client.post("/api/contracts", json={
            "company_id": "co-submit-idem", "contract_number": "SUB-IDEM-2",
            "title": "قرارداد ارسال تکرارناپذیر دوم"
        }).json()
        key = "contract-submit-idempotency-2026"
        headers = {"Idempotency-Key": key}
        url = f"/api/contracts/{first['id']}/submit?company_id=co-submit-idem"
        submitted = client.post(url, headers=headers)
        assert submitted.status_code == 200, submitted.text
        replay = client.post(url, headers=headers)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == submitted.json()
        reused = client.post(
            f"/api/contracts/{second['id']}/submit?company_id=co-submit-idem",
            headers=headers,
        )
        assert reused.status_code == 409, reused.text
        with connect() as db:
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE company_id=? AND entity_type='contract' AND entity_id=? "
                "AND action='contract.submitted'",
                ("co-submit-idem", str(first["id"])),
            ).fetchone()["total"]
            record_count = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.submit_for_approval'",
                ("co-submit-idem",),
            ).fetchone()["total"]
        assert audit_count == 1
        assert record_count == 1


def test_contract_approval_idempotency_replays_and_rejects_changed_decision():
    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": "co-approval-idem", "contract_number": "APR-IDEM-1",
            "title": "قرارداد تأیید تکرارناپذیر"
        }).json()
        contract_id = contract["id"]
        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id=co-approval-idem"
        )
        assert submitted.status_code == 200, submitted.text
        url = f"/api/contracts/{contract_id}/approvals?company_id=co-approval-idem"
        key = "contract-approval-idempotency-2026"
        headers = {"Idempotency-Key": key}
        payload = {
            "stage": "legal", "approver_id": "legal-reviewer",
            "decision": "approved", "comment": "تأیید حقوقی اولیه"
        }
        approval = client.post(url, headers=headers, json=payload)
        assert approval.status_code == 200, approval.text
        replay = client.post(url, headers=headers, json=payload)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == approval.json()
        mismatch = client.post(
            url, headers=headers, json={**payload, "comment": "توضیح متفاوت"}
        )
        assert mismatch.status_code == 409, mismatch.text
        with connect() as db:
            approval_count = db.execute(
                "SELECT COUNT(*) AS total FROM contract_approvals "
                "WHERE contract_id=? AND version_number=1 AND stage='legal'",
                (contract_id,),
            ).fetchone()["total"]
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE company_id=? AND entity_type='contract' AND entity_id=? "
                "AND action='contract.approval_recorded'",
                ("co-approval-idem", str(contract_id)),
            ).fetchone()["total"]
        assert approval_count == 1
        assert audit_count == 1

def _publish_template_for_revision_retry(client, company_id: str) -> int:
    created = client.post("/api/templates", json={
        "company_id": company_id,
        "code": "REVISION-IDEM",
        "name": "الگوی پایه برای آزمون تکرار نسخه",
        "body": "متن نسخه منتشرشده اولیه",
        "category": "خدمات",
        "scope": "company",
    })
    assert created.status_code == 201, created.text
    template_id = created.json()["id"]
    for action in ("submit", "approve", "publish"):
        response = client.post(
            f"/api/templates/{template_id}/{action}?company_id={company_id}"
        )
        assert response.status_code == 200, response.text
    return template_id


def test_template_revision_creation_replays_exact_response_and_allows_retry_after_state_change():
    company_id = "template-revision-idem-replay"
    with TestClient(app) as client:
        template_id = _publish_template_for_revision_retry(client, company_id)
        url = f"/api/templates/{template_id}/revisions?company_id={company_id}"
        key = "template-revision-replay-key-2026-0001"
        payload = {
            "name": "الگوی بازنگری‌شده",
            "body": "متن نسخه دوم که پس از انتشار نسخه اول ایجاد می‌شود",
            "category": "خدمات تخصصی",
        }

        first = client.post(url, headers={"Idempotency-Key": key}, json=payload)
        assert first.status_code == 201, first.text
        assert first.json()["version_number"] == 2
        assert first.json()["status"] == "DRAFT"

        # The template now has a DRAFT current version. A retry must replay
        # the committed response instead of returning a state conflict.
        replay = client.post(url, headers={"Idempotency-Key": key}, json=payload)
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        mismatch = client.post(
            url,
            headers={"Idempotency-Key": key},
            json={**payload, "body": "متن متفاوت برای همان کلید"},
        )
        assert mismatch.status_code == 409, mismatch.text

        new_command = client.post(
            url,
            headers={"Idempotency-Key": "template-revision-new-command-2026-0001"},
            json=payload,
        )
        assert new_command.status_code == 409, new_command.text

        with connect() as db:
            versions = db.execute(
                "SELECT version_number,status FROM contract_template_versions "
                "WHERE company_id=? AND template_id=? ORDER BY version_number",
                (company_id, template_id),
            ).fetchall()
            audit_count = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_template'
                     AND entity_id=? AND action='template.revision_created'""",
                (company_id, str(template_id)),
            ).fetchone()["n"]
            record_count = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation=? AND idempotency_key=?""",
                (company_id, "templates.revision.create:" + str(template_id), key),
            ).fetchone()["n"]
        assert [(row["version_number"], row["status"]) for row in versions] == [
            (1, "PUBLISHED"),
            (2, "DRAFT"),
        ]
        assert audit_count == 1
        assert record_count == 1


def test_template_revision_creation_same_key_concurrency_creates_one_revision_and_audit_event():
    company_id = "template-revision-idem-concurrent"
    with TestClient(app) as client:
        template_id = _publish_template_for_revision_retry(client, company_id)
        url = f"/api/templates/{template_id}/revisions?company_id={company_id}"
        key = "template-revision-concurrent-key-2026-0001"
        payload = {
            "name": "الگوی نسخه هم‌زمان",
            "body": "یک نسخه جدید با دو درخواست هم‌زمان اما یک کلید",
            "category": "خدمات",
        }
        barrier = __import__("threading").Barrier(2)

        def create_revision():
            barrier.wait(timeout=10)
            return client.post(url, headers={"Idempotency-Key": key}, json=payload)

        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_revision) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        with connect() as db:
            version_count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_template_versions "
                "WHERE company_id=? AND template_id=?",
                (company_id, template_id),
            ).fetchone()["n"]
            audit_count = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_template'
                     AND entity_id=? AND action='template.revision_created'""",
                (company_id, str(template_id)),
            ).fetchone()["n"]
        assert version_count == 2
        assert audit_count == 1


def test_template_revision_dashboard_reuses_retry_key_and_blocks_parallel_submit():
    from pathlib import Path
    source = (
        Path(__file__).resolve().parents[1] / "app" / "static" / "app.js"
    ).read_text(encoding="utf-8")
    assert "TEMPLATE_REVISION_PENDING_KEYS" in source
    assert "templateRevisionIdempotencyKey(scope, payload)" in source
    assert 'headers: { "Idempotency-Key": idempotencyKey }' in source
    assert "if (submit?.disabled) return;" in source
    assert "clearTemplateRevisionIdempotencyKey(scope)" in source


def test_template_creation_replays_exact_response_and_commits_side_effects_once():
    company_id = "template-create-idem-replay"
    with TestClient(app) as client:
        payload = {
            "company_id": company_id,
            "code": "TPL-CREATE-IDEM-01",
            "name": "الگوی آزمون ایجاد تکرارناپذیر",
            "body": "متن اولیه و تغییرناپذیر نسخه اول",
            "category": "خدمات",
            "scope": "company",
        }
        key = "template-create-replay-key-2026-0001"
        first_payload = {**payload, "category": "خدمات  پشتیبانی"}
        first = client.post(
            "/api/templates", headers={"Idempotency-Key": key}, json=first_payload
        )
        assert first.status_code == 201, first.text

        replay_payload = {**payload, "category": "خدمات پشتیبانی"}
        replay = client.post(
            "/api/templates", headers={"Idempotency-Key": key}, json=replay_payload
        )
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        mismatch = client.post(
            "/api/templates",
            headers={"Idempotency-Key": key},
            json={**payload, "body": "متن متفاوت برای همان کلید"},
        )
        assert mismatch.status_code == 409, mismatch.text

        duplicate_code = client.post(
            "/api/templates",
            headers={"Idempotency-Key": "template-create-new-key-2026-0001"},
            json={**payload, "name": "عنوان متفاوت با کد تکراری"},
        )
        assert duplicate_code.status_code == 409, duplicate_code.text

        template_id = first.json()["id"]
        with connect() as db:
            template_count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_templates "
                "WHERE company_id=? AND code=?",
                (company_id, payload["code"]),
            ).fetchone()["n"]
            version_count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_template_versions "
                "WHERE company_id=? AND template_id=?",
                (company_id, template_id),
            ).fetchone()["n"]
            audit_count = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_template'
                     AND entity_id=? AND action='template.created'""",
                (company_id, str(template_id)),
            ).fetchone()["n"]
            record_count = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='templates.create'
                     AND idempotency_key=?""",
                (company_id, key),
            ).fetchone()["n"]
        assert template_count == 1
        assert version_count == 1
        assert audit_count == 1
        assert record_count == 1


def test_template_creation_same_key_concurrency_creates_one_template_and_audit_event():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    company_id = "template-create-idem-concurrent"
    with TestClient(app) as client:
        payload = {
            "company_id": company_id,
            "code": "TPL-CREATE-IDEM-02",
            "name": "الگوی ثبت هم‌زمان",
            "body": "متن الگو برای دو درخواست هم‌زمان",
            "category": "خدمات",
            "scope": "company",
        }
        key = "template-create-concurrent-key-2026-0001"
        barrier = Barrier(2)

        def create_template_request():
            barrier.wait(timeout=10)
            return client.post(
                "/api/templates",
                headers={"Idempotency-Key": key},
                json=payload,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_template_request) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        template_id = responses[0].json()["id"]
        with connect() as db:
            template_count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_templates WHERE company_id=?",
                (company_id,),
            ).fetchone()["n"]
            version_count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_template_versions "
                "WHERE company_id=? AND template_id=?",
                (company_id, template_id),
            ).fetchone()["n"]
            audit_count = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_template'
                     AND entity_id=? AND action='template.created'""",
                (company_id, str(template_id)),
            ).fetchone()["n"]
        assert template_count == 1
        assert version_count == 1
        assert audit_count == 1


def test_template_creation_dashboard_reuses_retry_key_and_prevents_parallel_submit():
    from pathlib import Path
    source = (
        Path(__file__).resolve().parents[1] / "app" / "static" / "app.js"
    ).read_text(encoding="utf-8")
    assert "TEMPLATE_CREATE_PENDING_KEYS" in source
    assert "templateCreateIdempotencyKey(scope, payload)" in source
    assert 'replace(/\\s+/g, " ")' in source
    assert 'headers: { "Idempotency-Key": idempotencyKey }' in source
    assert "if (submit?.disabled) return;" in source
    assert "clearTemplateCreateIdempotencyKey(scope)" in source


def test_personal_template_creation_still_requires_authenticated_owner():
    with TestClient(app) as client:
        response = client.post("/api/templates", json={
            "company_id": "template-create-personal-auth",
            "code": "PERSONAL-REQUIRES-LOGIN",
            "name": "الگوی شخصی",
            "body": "متن محرمانه الگوی شخصی",
            "category": "شخصی",
            "scope": "personal",
        })
        assert response.status_code == 401, response.text


def test_template_lifecycle_transitions_replay_after_later_actions_and_retirement():
    company_id = "template-transition-idem-replay"
    with TestClient(app) as client:
        created = client.post("/api/templates", json={
            "company_id": company_id,
            "code": "TPL-TRANSITION-IDEM-01",
            "name": "الگوی آزمون بازیابی انتقال",
            "body": "متن نسخه اول",
            "category": "خدمات",
            "scope": "company",
        })
        assert created.status_code == 201, created.text
        template_id = created.json()["id"]

        def transition(action: str, key: str, version: int = 1):
            return client.post(
                f"/api/templates/{template_id}/{action}"
                f"?company_id={company_id}&version_number={version}",
                headers={"Idempotency-Key": key},
            )

        submit_key = "template-transition-submit-2026-0001"
        submit_first = transition("submit", submit_key)
        assert submit_first.status_code == 200, submit_first.text
        assert submit_first.json()["current_version_status"] == "REVIEW"
        submit_replay = transition("submit", submit_key)
        assert submit_replay.status_code == 200, submit_replay.text
        assert submit_replay.headers.get("idempotency-replayed") == "true"
        assert submit_replay.json() == submit_first.json()

        approve_key = "template-transition-approve-2026-0001"
        approve_first = transition("approve", approve_key)
        assert approve_first.status_code == 200, approve_first.text
        assert approve_first.json()["current_version_status"] == "APPROVED"

        publish_key = "template-transition-publish-2026-0001"
        publish_first = transition("publish", publish_key)
        assert publish_first.status_code == 200, publish_first.text
        assert publish_first.json()["current_version_status"] == "PUBLISHED"

        # Both prior commands must replay after the template moved to later states.
        assert transition("submit", submit_key).json() == submit_first.json()
        approved_replay = transition("approve", approve_key)
        assert approved_replay.status_code == 200, approved_replay.text
        assert approved_replay.headers.get("idempotency-replayed") == "true"
        assert approved_replay.json() == approve_first.json()

        revision = client.post(
            f"/api/templates/{template_id}/revisions?company_id={company_id}",
            json={
                "name": "الگوی نسخه دوم",
                "body": "متن نسخه دوم",
                "category": "خدمات",
            },
        )
        assert revision.status_code == 201, revision.text
        assert revision.json()["version_number"] == 2

        # The same action key cannot be reused for a different version.
        changed_version = transition("submit", submit_key, version=2)
        assert changed_version.status_code == 409, changed_version.text

        retire_key = "template-transition-retire-2026-0001"
        retired = transition("retire", retire_key, version=2)
        assert retired.status_code == 200, retired.text
        assert retired.json() == {
            "template_id": template_id,
            "active": False,
            "retired": True,
        }
        retire_replay = transition("retire", retire_key, version=2)
        assert retire_replay.status_code == 200, retire_replay.text
        assert retire_replay.headers.get("idempotency-replayed") == "true"
        assert retire_replay.json() == retired.json()

        # Publish replay is recoverable even after retirement made the template inactive.
        publish_replay_after_retire = transition("publish", publish_key, version=1)
        assert publish_replay_after_retire.status_code == 200, publish_replay_after_retire.text
        assert publish_replay_after_retire.headers.get("idempotency-replayed") == "true"
        assert publish_replay_after_retire.json() == publish_first.json()

        with connect() as db:
            audit_counts = {
                action: db.execute(
                    """SELECT COUNT(*) AS n FROM audit_events
                       WHERE company_id=? AND entity_type='contract_template'
                         AND entity_id=? AND action=?""",
                    (company_id, str(template_id), action),
                ).fetchone()["n"]
                for action in (
                    "template.submitted",
                    "template.approved",
                    "template.published",
                    "template.retired",
                )
            }
            idem_counts = {
                action: db.execute(
                    """SELECT COUNT(*) AS n FROM api_idempotency_records
                       WHERE company_id=? AND actor_id=0 AND operation=? AND idempotency_key=?""",
                    (company_id, "templates.transition." + action + ":" + str(template_id), key),
                ).fetchone()["n"]
                for action, key in (
                    ("submit", submit_key),
                    ("approve", approve_key),
                    ("publish", publish_key),
                    ("retire", retire_key),
                )
            }
        assert audit_counts == {
            "template.submitted": 1,
            "template.approved": 1,
            "template.published": 1,
            "template.retired": 1,
        }
        assert idem_counts == {
            "submit": 1,
            "approve": 1,
            "publish": 1,
            "retire": 1,
        }


def test_template_submit_same_key_concurrency_commits_one_audit_event():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    company_id = "template-transition-idem-concurrent"
    with TestClient(app) as client:
        created = client.post("/api/templates", json={
            "company_id": company_id,
            "code": "TPL-TRANSITION-IDEM-02",
            "name": "الگوی آزمون هم‌زمانی ارسال",
            "body": "متن پیش‌نویس",
            "category": "خدمات",
            "scope": "company",
        })
        assert created.status_code == 201, created.text
        template_id = created.json()["id"]
        key = "template-transition-submit-concurrent-2026-01"
        url = f"/api/templates/{template_id}/submit?company_id={company_id}&version_number=1"
        barrier = Barrier(2)

        def submit():
            barrier.wait(timeout=10)
            return client.post(url, headers={"Idempotency-Key": key})

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(submit) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [200, 200], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1
        with connect() as db:
            audit_count = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_template'
                     AND entity_id=? AND action='template.submitted'""",
                (company_id, str(template_id)),
            ).fetchone()["n"]
        assert audit_count == 1


def test_template_lifecycle_dashboard_keeps_transition_keys_until_success():
    from pathlib import Path
    source = (
        Path(__file__).resolve().parents[1] / "app" / "static" / "app.js"
    ).read_text(encoding="utf-8")
    handler_start = source.index('$("#template-governance-actions").addEventListener("click",async e=>{')
    handler_end = source.index('const TEMPLATE_REVISION_PENDING_KEYS', handler_start)
    handler = source[handler_start:handler_end]
    assert "TEMPLATE_TRANSITION_PENDING_KEYS" in source
    assert "templateTransitionIdempotencyKey(scope)" in handler
    assert 'headers:{"Idempotency-Key":idempotencyKey}' in handler
    assert '"&version_number="+encodeURIComponent(String(versionNumber))' in handler
    assert "button.disabled=true;" in handler
    assert "button.disabled=false;" in handler
    assert "clearTemplateTransitionIdempotencyKey(scope);" in handler
    assert "Retain the same key so a timeout or lost HTTP response can be replayed." in handler


def test_inactive_template_lifecycle_legacy_requests_keep_not_found_behavior():
    company_id = "template-transition-legacy-inactive"
    with TestClient(app) as client:
        created = client.post("/api/templates", json={
            "company_id": company_id,
            "code": "TPL-LEGACY-INACTIVE",
            "name": "الگوی آزمون رفتار قدیمی",
            "body": "متن الگو",
            "category": "خدمات",
            "scope": "company",
        })
        assert created.status_code == 201, created.text
        template_id = created.json()["id"]
        retired = client.post(
            f"/api/templates/{template_id}/retire?company_id={company_id}"
        )
        assert retired.status_code == 200, retired.text

        for action in ("submit", "approve", "publish", "retire"):
            response = client.post(
                f"/api/templates/{template_id}/{action}?company_id={company_id}"
            )
            assert response.status_code == 404, (
                action,
                response.status_code,
                response.text,
            )


def test_contract_submit_and_rejection_replay_after_newer_contract_version():
    company_id = "contract-version-pinned-replay"
    with TestClient(app) as client:
        created = client.post("/api/contracts", json={
            "company_id": company_id,
            "contract_number": "VERSION-PINNED-001",
            "title": "قرارداد نسخه‌محور",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        submit_key = "contract-submit-version-pinned-0001"
        submit_url = (
            f"/api/contracts/{contract_id}/submit"
            f"?company_id={company_id}&version_number=1"
        )
        submitted = client.post(
            submit_url, headers={"Idempotency-Key": submit_key}
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["version"] == 1
        assert submitted.json()["status"] == "review"

        approval_key = "contract-approval-version-pinned-0001"
        approval_url = (
            f"/api/contracts/{contract_id}/approvals"
            f"?company_id={company_id}&version_number=1"
        )
        rejected_payload = {
            "stage": "legal",
            "approver_id": "legal-reviewer-v1",
            "decision": "rejected",
            "comment": "رد نسخه اول با ذکر ایرادهای حقوقی",
        }
        rejected = client.post(
            approval_url,
            headers={"Idempotency-Key": approval_key},
            json=rejected_payload,
        )
        assert rejected.status_code == 200, rejected.text
        assert rejected.json() == {
            "status": "draft",
            "decision": "rejected",
            "stage": "legal",
        }

        # Rejection allows the author to create a new immutable version.
        version_url = f"/api/contracts/{contract_id}/versions?company_id={company_id}"
        new_version = client.post(
            version_url,
            headers={"Idempotency-Key": "contract-version-pinned-create-0002"},
            json={
                "title": "قرارداد پس از اصلاح",
                "body": "متن اصلاح‌شده پس از رد نسخه اول",
                "created_by": "contract-author",
            },
        )
        assert new_version.status_code == 201, new_version.text
        assert new_version.json()["version_number"] == 2

        # Exact response recovery for old immutable version 1 must survive
        # the contract current_version/status moving to version 2 / DRAFT.
        submit_replay = client.post(
            submit_url, headers={"Idempotency-Key": submit_key}
        )
        assert submit_replay.status_code == 200, submit_replay.text
        assert submit_replay.headers.get("idempotency-replayed") == "true"
        assert submit_replay.json() == submitted.json()

        rejection_replay = client.post(
            approval_url,
            headers={"Idempotency-Key": approval_key},
            json=rejected_payload,
        )
        assert rejection_replay.status_code == 200, rejection_replay.text
        assert rejection_replay.headers.get("idempotency-replayed") == "true"
        assert rejection_replay.json() == rejected.json()

        # Reusing either key for version 2 is a fingerprint conflict. A fresh
        # version-2 submission key creates a new, independent command.
        for endpoint, key, payload in (
            (submit_url, submit_key, None),
            (approval_url, approval_key, rejected_payload),
        ):
            target = endpoint.replace("version_number=1", "version_number=2")
            response = client.post(
                target,
                headers={"Idempotency-Key": key},
                json=payload,
            )
            assert response.status_code == 409, response.text

        submit_v2 = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company_id}&version_number=2",
            headers={"Idempotency-Key": "contract-submit-version-pinned-0002"},
        )
        assert submit_v2.status_code == 200, submit_v2.text
        assert submit_v2.json()["version"] == 2

        with connect() as db:
            approvals = db.execute(
                """SELECT version_number,stage,decision FROM contract_approvals
                   WHERE contract_id=? ORDER BY version_number,stage""",
                (contract_id,),
            ).fetchall()
            submit_events = db.execute(
                """SELECT version_number FROM audit_events
                   WHERE company_id=? AND entity_type='contract'
                     AND entity_id=? AND action='contract.submitted'
                   ORDER BY id""",
                (company_id, str(contract_id)),
            ).fetchall()
            approval_events = db.execute(
                """SELECT version_number FROM audit_events
                   WHERE company_id=? AND entity_type='contract'
                     AND entity_id=? AND action='contract.approval_recorded'""",
                (company_id, str(contract_id)),
            ).fetchall()
        assert [(row["version_number"], row["stage"], row["decision"]) for row in approvals] == [
            (1, "legal", "rejected")
        ]
        assert [row["version_number"] for row in submit_events] == [1, 2]
        assert [row["version_number"] for row in approval_events] == [1]


def test_contract_workflow_ui_scopes_pending_keys_and_requests_to_version():
    from pathlib import Path
    source = (
        Path(__file__).resolve().parents[1] / "app" / "static" / "app.js"
    ).read_text(encoding="utf-8")
    start = source.index('$("#contract-workflow-form").addEventListener("submit",async e=>{')
    end = source.index("const SUPPLIER_CREATE_PENDING_KEY", start)
    handler = source[start:end]
    assert 'const versionNumber=Number(contract?.current_version);' in handler
    assert 'const versionQuery=companyQuery+"&version_number="+encodeURIComponent(String(versionNumber));' in handler
    assert 'const scope="submit:"+companyId+":"+id+":"+versionNumber;' in handler
    assert 'const scope="approval:"+companyId+":"+id+":"+versionNumber+":"+data.stage;' in handler
    assert 'contract_id:id,action:"submit",\n        version_number:versionNumber' in handler
    assert 'contract_id:id,version_number:versionNumber,' in handler
    assert "versionQuery" in handler
    assert '&version_number="+encodeURIComponent' in handler
    assert 'Keep the same version-scoped key after uncertain network/timeout failures.' in handler


def test_contract_submission_and_approval_legacy_calls_still_target_current_version():
    company_id = "contract-version-pinned-legacy"
    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": company_id,
            "contract_number": "VERSION-PINNED-LEGACY",
            "title": "سازگاری API قدیمی",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]

        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company_id}"
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["version"] == 1

        approved = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company_id}",
            json={
                "stage": "legal",
                "approver_id": "legacy-legal",
                "decision": "approved",
                "comment": "درخواست قدیمی بدون پارامتر نسخه",
            },
        )
        assert approved.status_code == 200, approved.text



def test_approval_audit_failure_rolls_back_decision_and_idempotency_claim(
    monkeypatch,
):
    """An approval is not committed unless its audit event commits atomically."""
    company = "approval-audit-outage"
    key = "approval-audit-outage-idempotency-0001"

    with TestClient(app, raise_server_exceptions=False) as client:
        created = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "APR-AUDIT-OUTAGE-001",
            "title": "قرارداد آزمون توقف ثبت تأیید در اختلال ممیزی",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}"
        )
        assert submitted.status_code == 200, submitted.text

        with connect() as db:
            audit_before = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract'
                     AND entity_id=?""",
                (company, str(contract_id)),
            ).fetchone()["n"]

        def fail_approval_audit(*_args, **_kwargs):
            raise OSError("simulated approval audit store outage")

        monkeypatch.setattr("app.workflow.write_audit", fail_approval_audit)
        response = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers={"Idempotency-Key": key},
            json={
                "stage": "legal",
                "approver_id": "legal-reviewer",
                "decision": "approved",
                "comment": "آزمون شکست ثبت ممیزی",
            },
        )
        assert response.status_code == 503, response.text
        assert "تصمیم تأیید ثبت نشد" in response.json()["detail"]
        assert "simulated approval audit store outage" not in response.text

        with connect() as db:
            contract = db.execute(
                "SELECT status,approved_version,current_version FROM contracts "
                "WHERE id=? AND company_id=?",
                (contract_id, company),
            ).fetchone()
            approval_count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_approvals "
                "WHERE contract_id=? AND version_number=1",
                (contract_id,),
            ).fetchone()["n"]
            audit_after = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract'
                     AND entity_id=?""",
                (company, str(contract_id)),
            ).fetchone()["n"]
            idempotency_count = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.approval.record'
                     AND idempotency_key=?""",
                (company, key),
            ).fetchone()["n"]

        assert contract["status"] == "review"
        assert contract["approved_version"] is None
        assert contract["current_version"] == 1
        assert approval_count == 0
        assert audit_after == audit_before
        assert idempotency_count == 0
